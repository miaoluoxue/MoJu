"""Build the standalone skill and an extractable local plugin marketplace."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

BASE = Path(__file__).resolve().parent


def build(base=BASE):
    dist = base/'dist'
    dist.mkdir(exist_ok=True)
    skill = base/'skills'/'moju'
    files = {'SKILL.md': skill/'SKILL.md'}
    for subdir in ('templates', 'references', 'assets'):
        for path in sorted((skill/subdir).rglob('*')):
            if path.is_file() and not path.is_symlink() and not any(
                    p.startswith('.') or p == '__pycache__' for p in path.relative_to(skill).parts):
                files[path.relative_to(skill).as_posix()] = path
    for module in sorted(base.glob('moju*.py')):
        files['scripts/' + module.name] = module
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES'):
        files[name] = base/name
    with ZipFile(dist/'moju.skill', 'w', ZIP_DEFLATED) as standalone, \
            ZipFile(dist/'moju-plugin.zip', 'w', ZIP_DEFLATED) as plugin:
        for name, path in files.items():
            standalone.write(path, 'moju/' + name)
            plugin.write(path, 'skills/moju/' + name)
        for name in ('.claude-plugin/marketplace.json', '.claude-plugin/plugin.json',
                     'LICENSE', 'THIRD_PARTY_NOTICES'):
            plugin.write(base/name, name)


if __name__ == '__main__':
    build()
