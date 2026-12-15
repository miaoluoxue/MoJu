"""Build a standalone installable skill with the canonical Python module."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
base = Path(__file__).resolve().parent
if __name__ == '__main__':
    (base/'dist').mkdir(exist_ok=True)
    with ZipFile(base/'dist/moju.skill','w',ZIP_DEFLATED) as z:
        z.write(base/'skills/moju/SKILL.md','moju/SKILL.md')
        for module in ('moju','moju_jobs','moju_batch','moju_panel'):
            z.write(base/(module+'.py'),'moju/scripts/'+module+'.py')
        for name in ('LICENSE','THIRD_PARTY_NOTICES'):
            z.write(base/name,'moju/'+name)
