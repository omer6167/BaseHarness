"""Session connection, rule list and session summary, through the real command line."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Tests'))
import test_clean

CLAUDE = '.claude/settings.local.json'
PERMISSION = {'permissions':{'allow':['Bash(npm test:*)']}}


class Session(test_clean.CleanStart):
    # Reuse the temporary workspace, not the inherited tests.
    test_identity = test_dashboard = test_next_step = None

    def setUp(self):
        super().setUp()
        self.home = self.copy('Work')
        self.init(self.home)
        self.app = self.base/'app'
        self.app.mkdir()
        subprocess.run(['git','init','-q',str(self.app)],check=True)
        (self.app/'STATUS.md').write_text('# Status\n\n## Next\n1. Leap years\n',encoding='utf-8')

    def cli(self, *args, code=0, stdin=None, cwd=None):
        done = subprocess.run([sys.executable,'-I','-B','-X','utf8',str(self.home/'Core'/'harness.py'),*args],
                              cwd=cwd or self.app,env=self.env,input=stdin,capture_output=True,timeout=30)
        self.assertEqual(done.returncode,code,done.stderr.decode('utf-8'))
        return (done.stdout+done.stderr).decode('utf-8')

    def link(self):
        self.cli('import','.','--name','App')
        self.cli('automation','--enable','--confirm')

    def settings(self):
        return json.loads((self.app/CLAUDE).read_text(encoding='utf-8'))

    def write(self, data, indent=2):
        (self.app/CLAUDE).parent.mkdir(exist_ok=True)
        (self.app/CLAUDE).write_text(json.dumps(data,indent=indent),encoding='utf-8')

    def start(self):
        """Run the installed hook the way the client does."""
        found = [e['command'] for g in self.settings()['hooks']['SessionStart'] for e in g['hooks'] if ' hook claude ' in e['command']]
        self.assertEqual(len(found),1)
        event = {'hook_event_name':'SessionStart','session_id':'s1','cwd':str(self.app),'source':'startup'}
        out = json.loads(self.cli('hook','claude',found[0].split()[-1],stdin=json.dumps(event).encode()))
        return out.get('hookSpecificOutput',{}).get('additionalContext','')

    def test_permission_added_by_the_client_keeps_the_connection(self):
        self.link()
        self.assertIn('Harness Core',self.start())
        self.write({**PERMISSION,**self.settings()},indent=4)
        self.assertIn('Harness Core',self.start())
        self.cli('check')

    def test_existing_settings_are_kept(self):
        other = {'hooks':[{'type':'command','command':'echo mine'}]}
        before = {**PERMISSION,'hooks':{'Stop':[other]}}
        self.write(before)
        self.link()
        self.assertIn('Harness Core',self.start())
        self.assertEqual(self.settings()['permissions'],PERMISSION['permissions'])
        self.assertIn(other,self.settings()['hooks']['Stop'])
        self.cli('automation','--disable','--confirm')
        self.assertEqual(self.settings(),before)
        self.assertFalse((self.app/'.codex').exists())

    def test_disable_leaves_only_what_the_client_wrote(self):
        self.link()
        self.write({**self.settings(),**PERMISSION})
        self.cli('automation','--disable','--confirm')
        self.assertEqual(self.settings(),PERMISSION)
        status = subprocess.run(['git','status','--porcelain','-uall'],cwd=self.app,capture_output=True,check=True).stdout
        self.assertNotIn(b'settings.local.json',status)

    def test_disable_without_other_settings_restores_the_project(self):
        self.link()
        self.cli('automation','--disable','--confirm')
        self.assertFalse((self.app/'.claude').exists())
        self.assertFalse((self.app/'.codex').exists())

    def test_changed_hook_is_rejected_and_reported(self):
        self.link()
        data = self.settings()
        data['hooks']['Stop'][0]['hooks'][0]['timeout'] = 99
        self.write(data)
        self.assertEqual(self.start(),'')
        self.assertIn('Oturum bağlantısı çalışmıyor',self.cli('check',code=1))
        self.cli('automation','--disable','--confirm')
        self.cli('automation','--enable','--confirm')
        self.assertIn('Harness Core',self.start())

    def test_broken_or_shared_settings_are_not_touched(self):
        self.cli('import','.','--name','App')
        self.write({})
        file = self.app/CLAUDE
        file.write_text('{broken',encoding='utf-8')
        self.cli('automation','--enable','--confirm',code=2)
        self.assertEqual(file.read_text(encoding='utf-8'),'{broken')
        self.write(PERMISSION)
        subprocess.run(['git','add','-f',CLAUDE],cwd=self.app,check=True)
        self.assertIn('Git ile paylaşılan',self.cli('automation','--enable','--confirm',code=2))
        self.assertEqual(self.settings(),PERMISSION)

    def test_every_rule_is_listed(self):
        for i in range(13):
            self.cli('instructions','add',f'Rule {i}','--category','Code','--note',f'Text {i}','--confirm')
        self.assertEqual(self.cli('instructions','list').count(' · Rule '),13)
        short = self.cli('instructions','list','--limit','5')
        self.assertEqual(short.count(' · Rule '),5)
        self.assertIn('Gösterilen 5',short)

    def test_one_bad_record_does_not_hide_the_others(self):
        for i in range(3):
            self.cli('instructions','add',f'Rule {i}','--category','Code','--note',f'Text {i}','--confirm')
        files = sorted((self.home/'Instructions').glob('*.json'))
        data = json.loads(files[0].read_text(encoding='utf-8'))
        files[0].write_text(json.dumps(dict(data,**{'not':'max token: 4000'})),encoding='utf-8')
        files[1].write_text('{broken',encoding='utf-8')
        out = self.cli('instructions','list')
        self.assertEqual(out.count(' · Rule '),1)
        self.assertIn(files[0].name,out)
        self.assertIn(files[1].name,out)
        self.assertNotIn('4000',out)

    def test_summary_mentions_reviews_only_when_the_user_is_needed(self):
        self.link()
        for text in (self.start(),self.cli('resume','--brief')):
            for word in ('rapor','gereksinim','Takip','Güvenlik','Karar'):
                self.assertNotIn(word,text)
        with (self.app/'STATUS.md').open('a',encoding='utf-8') as f:
            f.write('\n- Karar bekliyor: Yayın tarihi\n')
        self.assertIn('Karar bekliyor',self.start())
        self.assertIn('Karar bekliyor',self.cli('resume','--brief'))


if __name__ == '__main__':
    unittest.main()
