"""Optional project guidelines and offline screenshot evidence for MoJu."""
import argparse
import codecs
import json
import os
from pathlib import Path
import stat
import sys
import tempfile


_GUIDE = '''### MoJu · 本轮交付约定
- 以当前已批准的任务和项目规则为准。保持现有行为，不越过允许范围，不替用户发布、推送、付费、扩权、覆盖或删除既有工作。
- 先复现问题，再用可执行的最小切片验证目标。不可降低验收标准、弱化测试、以占位数据替代功能。
- 对专业设计先查对应版本的一手资料；无法核实时如实记录，不伪造搜索或来源。不要上传敏感内容。
- 对每项交付写出本轮命令、退出码和实际结果或截图位置；列明失败与未验证项。不能把后续计划写成已完成。
'''
_MARKER = b'<!-- moju:guidelines:'


def _block(origin):
    return (_MARKER + origin + b' -->\n' + _GUIDE.encode('utf-8') +
            _MARKER + b'end -->\n\n')


def guidelines(root, *, approve=False, remove=False):
    """Only insert/remove a byte-exact known prefix; never erase user edits."""
    if not approve:
        raise ValueError('Writing AGENTS.md requires explicit permission and --approve')
    if not root.is_dir():
        raise ValueError('Expected an existing project directory')
    path = root.resolve() / 'AGENTS.md'
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Expected an ordinary project AGENTS.md, not a link')
    exists = path.exists()
    original = path.read_bytes() if exists else b''
    original.decode('utf-8')
    bom = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b''
    body = original[len(bom):]
    origin = next((tag for tag in (b'new', b'existing') if body.startswith(_block(tag))), None)
    if origin and body.count(_MARKER) != 2 or not origin and _MARKER in body:
        raise ValueError('Ambiguous or modified MoJu block; inspect AGENTS.md manually')
    if bool(origin) != remove:
        return 'unchanged'
    if remove:
        result = bom + body[len(_block(origin)):]
    else:
        result = bom + _block(b'existing' if exists else b'new') + body
    if not exists:
        with path.open('xb') as f:
            f.write(result)
    elif remove and origin == b'new' and not result:
        if path.read_bytes() != original:
            raise ValueError('Concurrent AGENTS.md edit')
        path.unlink()
    else:
        mode = stat.S_IMODE(path.stat().st_mode)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(result)
        try:
            if path.is_symlink() or path.read_bytes() != original:
                raise ValueError('Concurrent AGENTS.md edit')
            tmp.chmod(mode & 0o777)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    return 'removed' if remove else 'installed'


def _load(path, Image):
    with Image.open(path) as img:
        if img.width * img.height > 24000000:
            raise ValueError('Use a screenshot of at most 24 megapixels')
        return img.convert('RGB')


def _measure(img, regions):
    from PIL import ImageChops, ImageStat
    gray = img.convert('L')
    stats = ImageStat.Stat(gray)
    hist = gray.histogram()
    count = img.width * img.height
    edges = 0
    pairs = 0
    for dx, dy in ((1, 0), (0, 1)):
        w, h = img.width - dx, img.height - dy
        if w and h:
            diff = ImageChops.difference(gray.crop((0, 0, w, h)), gray.crop((dx, dy, img.width, img.height)))
            edges += sum(diff.histogram()[24:])
            pairs += w * h
    patches = {}
    for name, (x, y, w, h) in regions.items():
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > img.width or y + h > img.height:
            raise ValueError(f'Invalid region {name}: outside image or empty')
        patches[name] = ImageStat.Stat(gray.crop((x, y, x+w, y+h))).mean[0]
    report = {'size': list(img.size), 'mean_luma': stats.mean[0], 'rms_contrast': stats.stddev[0],
              'shadow_clip_fraction': sum(hist[:3])/count, 'highlight_clip_fraction': sum(hist[-3:])/count,
              'mean_saturation': ImageStat.Stat(img.convert('HSV')).mean[1]/255,
              'edge_density': edges/max(1, pairs), 'patch_luma': patches}
    if 'lit' in patches and 'shadow' in patches:
        report['lit_shadow_ratio'] = patches['lit']/patches['shadow'] if patches['shadow'] else None
    return report


def look(path, *, ref=None, output=None, patches=()):
    try:
        from PIL import Image, ImageChops, ImageStat
    except ImportError as exc:
        raise ValueError('Install Pillow in your chosen virtual environment to use look') from exc
    regions = {}
    for raw in patches:
        name, _, rect = raw.partition('=')
        if not name or name in regions or len(rect.split(',')) != 4:
            raise ValueError('Use a unique --patch name=x,y,width,height')
        regions[name] = tuple(map(int, rect.split(',')))
    img = _load(path, Image)
    data = {'current': _measure(img, regions)}
    images = [img]
    if ref is not None:
        other = _load(ref, Image)
        if img.size != other.size:
            raise ValueError('Use the same resolution for both screenshots')
        data['reference'] = _measure(other, regions)
        diff = ImageChops.difference(img, other)
        data['mean_abs_rgb_error'] = sum(ImageStat.Stat(diff).mean) / 3
        images.append(other)
    if output:
        sheet = Image.new('RGB', (4*320, 200*len(images)), '#e7ebee')
        for row, source in enumerate(images):
            thumb = source.copy()
            thumb.thumbnail((312,192))
            gray = thumb.convert('L')
            squint = gray.point([0 if k < 85 else 255 if k > 170 else 127 for k in range(256)])
            small = thumb.copy()
            small.thumbnail((100, 66))
            for col, tile in enumerate((thumb, gray, squint, small)):
                sheet.paste(tile, (col*320 + (320-tile.width)//2, row*200 + (200-tile.height)//2))
        with output.open('xb') as f:
            sheet.save(f, format='PNG')
    return data


def main(argv):
    parser = argparse.ArgumentParser(prog='moju')
    commands = parser.add_subparsers(dest='action', required=True)
    install = commands.add_parser('agents', help='Opt in to a reversible project AGENTS.md block')
    install.add_argument('--root', required=True, type=Path)
    install.add_argument('--approve', action='store_true')
    install.add_argument('--remove', action='store_true')
    check = commands.add_parser('look', help='Compare screenshots offline; optional Pillow dependency')
    check.add_argument('image', type=Path)
    check.add_argument('--ref', type=Path)
    check.add_argument('--patch', action='append', default=[])
    check.add_argument('-o', '--output', type=Path, help='New PNG sheet path, never overwritten')
    a = parser.parse_args(argv)
    try:
        if a.action == 'agents':
            print(guidelines(a.root, approve=a.approve, remove=a.remove))
        else:
            print(json.dumps(look(a.image, ref=a.ref, output=a.output, patches=a.patch), indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
