import unittest,json,os
from unittest.mock import patch
from urllib.error import HTTPError
from fastapi.testclient import TestClient
import main,connectors

class ManagerTests(unittest.TestCase):
    def setUp(self):
        connectors.deactivate();connectors.registry.clear()
        self.c=TestClient(main.app,base_url='http://127.0.0.1:8000')
    def tearDown(self):
        connectors.deactivate();connectors.registry.clear()
    def add(self,p='claude',key='mock-secret-123'):
        r=self.c.post('/api/ai/connectors',json={'label':p,'provider':p,'model':'test-model','key':key,'consent':True})
        self.assertEqual(r.status_code,200,r.text);self.assertNotIn(key,r.text)
        return r.json()['connections'][-1]['id']
    def test_key_first_workflow(self):
        key='mock-key-first-123'
        with patch('connectors.urlopen') as m:
            r=self.c.post('/api/ai/connectors',json={'provider':'claude','key':key})
            self.assertEqual(r.status_code,200,r.text);self.assertNotIn(key,r.text);m.assert_not_called()
            rec=r.json()['connections'][0];cid=rec['id'];self.assertEqual(rec['label'],'Claude');self.assertEqual(rec['model'],'');self.assertFalse(rec['active'])
            base=f'/api/ai/connectors/{cid}'
            self.assertEqual(self.c.post(base+'/test',json={'consent':True}).status_code,422);m.assert_not_called()
            m.return_value.__enter__.return_value.read.return_value=b'{"data":[{"id":"test-model"}]}'
            self.assertEqual(self.c.post(base+'/models',json={}).json()['models'],['test-model'])
            self.assertEqual(self.c.put(base+'/model',json={'model':'test-model'}).status_code,200)
            m.return_value.__enter__.return_value.read.return_value=b'{"content":[{"text":"OK"}]}'
            self.assertEqual(self.c.post(base+'/test',json={'consent':True}).status_code,200)
            self.assertEqual(self.c.post(base+'/activate',json={}).status_code,200)
            self.assertTrue(self.c.get('/api/ai/status').json()['enabled'])
            self.assertEqual(self.c.put(base+'/model',json={'model':'another-model'}).status_code,200)
            self.assertFalse(self.c.get('/api/ai/status').json()['enabled'])
    def test_key_invalid_does_not_echo(self):
        key='invalid secret value'
        r=self.c.post('/api/ai/connectors',json={'provider':'claude','key':key})
        self.assertEqual(r.status_code,422);self.assertNotIn(key,r.text)
        self.assertEqual(self.c.get('/api/ai/connectors').json()['connections'],[])
    def test_paste_formatting_claude_and_gemini(self):
        for provider,raw,expected in [('claude','  Bearer "sk-ant-mock-\n  secret-123"\u200b ','sk-ant-mock-secret-123'),('gemini','\ufeff AIzaMock\u200b Key123\t','AIzaMockKey123')]:
            with patch('connectors.urlopen') as call:
                r=self.c.post('/api/ai/connectors',json={'provider':provider,'key':raw})
                self.assertEqual(r.status_code,200,r.text);self.assertNotIn(expected,r.text);call.assert_not_called()
                cid=r.json()['connections'][-1]['id'];self.assertEqual(connectors.registry[cid]['key'],expected)
                call.return_value.__enter__.return_value.read.return_value=b'{"data":[{"id":"test-model"}]}' if provider=='claude' else b'{"models":[]}'
                self.assertEqual(self.c.post(f'/api/ai/connectors/{cid}/models',json={}).status_code,200)
                headers={k.lower():v for k,v in call.call_args.args[0].header_items()}
                self.assertEqual(headers['x-api-key' if provider=='claude' else 'x-goog-api-key'],expected)
    def test_masked_and_incomplete_key(self):
        for key in ['sk-ant-...1234','sk-ant-••••1234','z9x2','not a real key']:
            r=self.c.post('/api/ai/connectors',json={'provider':'claude','key':key})
            self.assertEqual(r.status_code,422);self.assertNotIn(key,r.text)
    def test_discovery_authentication_error(self):
        cid=self.add()
        with patch('connectors.urlopen',side_effect=HTTPError('https://api.anthropic.com',401,'bad',{},None)):
            r=self.c.post(f'/api/ai/connectors/{cid}/models',json={})
            self.assertEqual(r.status_code,422);self.assertIn('Authentication failed',r.text)
            self.assertNotIn('mock-secret',r.text)
    def test_switch_and_remove(self):
        a=self.add();b=self.add('gemini','mock-secret-456')
        self.assertEqual(self.c.post(f'/api/ai/connectors/{a}/activate').status_code,422)
        with patch('connectors.urlopen') as m:
            m.return_value.__enter__.return_value.read.return_value=b'{"content":[{"text":"OK"}]}'
            self.assertEqual(self.c.post(f'/api/ai/connectors/{a}/test',json={'consent':True}).status_code,200)
            self.assertEqual(self.c.post(f'/api/ai/connectors/{a}/activate').status_code,200)
            self.assertEqual(self.c.get('/api/ai/status').json()['provider'],'claude')
            m.return_value.__enter__.return_value.read.return_value=b'{"candidates":[{"content":{"parts":[{"text":"OK"}]}}]}'
            self.assertEqual(self.c.post(f'/api/ai/connectors/{b}/test',json={'consent':True}).status_code,200)
            self.assertEqual(self.c.get('/api/ai/status').json()['provider'],'claude')
            self.assertEqual(self.c.post(f'/api/ai/connectors/{b}/activate').status_code,200)
            self.assertEqual(self.c.get('/api/ai/status').json()['provider'],'gemini')
            self.assertEqual(os.environ['WW_AI_KEY'],'mock-secret-456')
        self.c.delete(f'/api/ai/connectors/{b}');self.assertFalse(self.c.get('/api/ai/status').json()['enabled']);self.assertEqual(len(self.c.get('/api/ai/connectors').json()['connections']),1)
    def test_discovery(self):
        with patch('connectors.urlopen') as m:
            m.return_value.__enter__.return_value.read.return_value=b'{"data":[{"id":"test-model"}]}'
            r=self.c.post('/api/ai/models',json={'provider':'claude','key':'mock-secret-123'});self.assertEqual(r.json()['models'],['test-model']);self.assertNotIn('mock-secret',r.text)
            self.assertEqual(m.call_args.args[0].get_method(),'GET');self.assertEqual(m.call_args.args[0].full_url,'https://api.anthropic.com/v1/models?limit=100')
            m.return_value.__enter__.return_value.read.return_value=b'{"models":[{"name":"models/text-model","supportedGenerationMethods":["generateContent"]},{"name":"models/embed","supportedGenerationMethods":["embedContent"]}]}'
            r=self.c.post('/api/ai/models',json={'provider':'gemini','key':'mock-secret-123'});self.assertEqual(r.json()['models'],['text-model'])
    def test_failed_test_and_no_consent(self):
        a=self.add();self.assertEqual(self.c.post(f'/api/ai/connectors/{a}/test',json={}).status_code,403)
        with patch('connectors.urlopen',side_effect=HTTPError('https://api.anthropic.com',401,'bad',{},None)):
            r=self.c.post(f'/api/ai/connectors/{a}/test',json={'consent':True});self.assertEqual(r.status_code,422);self.assertIn('Authentication failed',r.text)
        self.assertFalse(self.c.get('/api/ai/connectors').json()['connections'][0]['verified'])
    def test_offline_and_secret(self):
        a=self.add();r=self.c.post('/api/ai/connectors/offline',json={});self.assertEqual(len(r.json()['connections']),1);self.assertNotIn('mock-secret',r.text)
        r=self.c.post('/api/ai/models',json={'provider':'bad','key':'mock-secret-123'});self.assertEqual(r.status_code,422);self.assertNotIn('mock-secret',r.text)
        self.assertEqual(self.c.post('/api/ai/connectors',headers={'Origin':'https://evil.invalid'},json={}).status_code,403)
