"""Run on temporary workspaces, without connecting to real agent profiles."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

PROBE = """
import sys, json, threading
from pathlib import Path
from urllib import request, error
sys.path.insert(0, str(Path.cwd() / 'Core'))
import harness as h
import desk, personal as p

root = Path.cwd()
assert p.location(h) == root and h.home() == root/'Projects'/'.local'
assert p.metadata(h,root) == root/'Settings'/'harness.json'
view = desk.snapshot(h)
for field in ('rows','events','errors','projects','agents','learning','activity','localInventory'):
    assert not view[field], field
assert view['inventory']['groups'] == {'Harness':2}, view['inventory']['groups']
with desk.Local(h) as server:
    url = 'http://' + server.host
    opener = request.build_opener(request.ProxyHandler({}))
    def fetch(path, data=None, key=True):
        headers = {'Origin':url, 'Content-Type':'application/json'}
        if key:
            headers['X-Harness'] = server.key
        body = json.dumps(data).encode() if data is not None else None
        req = request.Request(url+path, data=body, headers=headers)
        thread = threading.Thread(target=server.handle_request)
        thread.start()
        try:
            with opener.open(req, timeout=5) as response:
                if path.startswith('/mascot/'):
                    assert response.headers.get_content_type() == 'image/png'
                    return response.read()
                if path == '/':
                    assert "img-src 'self'" in response.headers['Content-Security-Policy']
                return response.read().decode()
        finally:
            thread.join(5)
    assert server.key in fetch('/')
    for name in ('work','wave','read','guard','done','rest'):
        path = '/mascot/' + name + '.png'
        image = fetch(path)
        assert image == (root/'Dashboard'/path[1:]).read_bytes()
        assert image.startswith(bytes.fromhex('89504e470d0a1a0a'))
    # A local replacement is served on the very next request.
    wave = root/'Dashboard/mascot/wave.png'
    wave.write_bytes(image)
    assert fetch('/mascot/wave.png') == image
    wave.write_bytes(b'invalid')
    (wave.parent/'private.png').write_bytes(image)
    for name in ('private','wave'):
        try:
            fetch('/mascot/' + name + '.png')
        except error.HTTPError as e:
            assert e.code == 404
        else:
            raise AssertionError('Unexpected public asset')
    assert fetch('/desk.js') and fetch('/en.js') and fetch('/desk.css')
    try:
        fetch('/read',{},False)
    except error.HTTPError as e:
        assert e.code == 403
    else:
        raise AssertionError('Missing local session check')
    inv = json.loads(fetch('/read',{}))['inventory']
    assert json.loads(fetch('/skill',{'id':inv['items'][0]['copies'][0]['id']}))['text']
    for language in ('en','tr'):
        fetch('/change',{'action':'settings','key':'language','value':language})
        assert f'<meta name="lang" content="{language}">' in fetch('/')
    for enabled in (True,False):
        fetch('/change',{'action':'settings','key':'localInventory','value':enabled})
        data = json.loads(fetch('/read',{}))
        assert data['localInventory'] == enabled
        assert any(r['name']=='demo-skill' for r in data['inventory']['items']) == enabled
    fetch('/change',{'action':'add','domain':'instructions','title':'Test kuralı','category':'Demo','note':'Testleri çalıştır.'})
    assert len(json.loads(fetch('/read',{}))['rows']) == 1
"""

NEXT = """
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / 'Core'))
import harness as h, context_view as c, desk
for text, expected in (
    ('# Status\\n\\n## Last\\n- Done\\n\\n## Next\\n1. Leap years\\n2. Reminders\\n', 'Leap years'),
    ('## Next steps\\n- [x] Old\\n- [ ] **New** one\\n## Later\\n- Other\\n', 'New one'),
    ('## Sıradaki iş\\n\\nTek cümle.\\n', 'Tek cümle.'),
    ('## Context\\n- Not a step\\n', None),
    ('## Next\\n- [x] All done\\n', None),
):
    assert c.status_next(h, text) == expected, (text, c.status_next(h, text))
card = desk.snapshot(h)['projects'][0]['brief']
assert card['next'] == 'Leap years' and card['now'] == ['Month view works'], card
"""

class CleanStart(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.profile = self.base/'profile'
        demo = self.profile/'.codex'/'skills'/'demo-skill'
        demo.mkdir(parents=True)
        (demo/'SKILL.md').write_text('# Demo',encoding='utf-8')
        self.alt = self.base/'alternate'
        self.env = dict(os.environ, HOME=str(self.profile), USERPROFILE=str(self.profile),
                        HARNESS_HOME=str(self.alt), MYHARNESS_HOME=str(self.alt),
                        CODEX_HOME=str(self.profile/'.codex'), CLAUDE_CONFIG_DIR=str(self.profile/'.claude'))

    def copy(self, name):
        dest = self.base/name
        (dest/'Core').mkdir(parents=True)
        for file in (ROOT/'Core').glob('*.py'):
            shutil.copyfile(file,dest/'Core'/file.name)
        for skill in ('harness-project','harness-security'):
            path = Path('Core')/'skills'/skill/'SKILL.md'
            (dest/path).parent.mkdir(parents=True)
            shutil.copyfile(ROOT/path,dest/path)
        (dest/'Dashboard').mkdir()
        (dest/'Dashboard/mascot').mkdir()
        for name in ('work','wave','read','guard','done','rest'):
            image = Path('Dashboard/mascot')/(name+'.png')
            shutil.copyfile(ROOT/image,dest/image)
        for name in ('desk.js','en.js','desk.html','desk.css'):
            shutil.copyfile(ROOT/'Dashboard'/name,dest/'Dashboard'/name)
        for folder in ('Instructions','Memory','Resources','Skills','Projects','Agents','Settings'):
            (dest/folder).mkdir()
        return dest

    def invoke(self, dest, *args):
        subprocess.run([sys.executable,'-I','-B','-X','utf8',*args],cwd=dest,
                       env=self.env,check=True,stdout=subprocess.DEVNULL,timeout=30)

    def init(self,dest):
        self.invoke(dest,'Core/harness.py','memory','init','--confirm')
        self.assertFalse(self.alt.exists())
        return json.loads((dest/'Settings'/'harness.json').read_text(encoding='utf-8'))['id']

    def test_identity(self):
        first, second = self.copy('A'), self.copy('B')
        uid = self.init(first)
        self.assertEqual(uid,self.init(first))
        self.assertNotEqual(uid,self.init(second))

    def test_dashboard(self):
        dest = self.copy('Demo çalışma')
        self.init(dest)
        self.invoke(dest,'-c',PROBE)
        self.assertFalse(self.alt.exists())

    def test_next_step(self):
        dest = self.copy('Next')
        self.init(dest)
        app = self.base/'garden'
        app.mkdir()
        subprocess.run(['git','init','-q',str(app)],check=True)
        (app/'STATUS.md').write_text('# Status\n\n## Last\n- Month view works\n\n## Next\n1. Leap years\n',encoding='utf-8')
        self.invoke(dest,'Core/harness.py','import',str(app),'--name','Garden')
        self.invoke(dest,'-c',NEXT)
        text = subprocess.run([sys.executable,'-I','-B','-X','utf8','Core/harness.py','resume','Garden','--brief'],
                              cwd=dest,env=self.env,check=True,capture_output=True,timeout=30).stdout.decode('utf-8')
        self.assertIn('(STATUS.md) · Leap years',text)

if __name__ == '__main__':
    unittest.main()
