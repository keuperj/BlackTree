import os
import ssl
import subprocess

import pytest

from blacktree import __main__ as startup


@pytest.fixture
def launch(monkeypatch,tmp_path):
    for key in ('HOST','PORT','TLS_CERT','TLS_KEY','ORIGIN'):
        monkeypatch.delenv('BLACKTREE_'+key,raising=False)
    monkeypatch.setenv('BLACKTREE_HOME',str(tmp_path/'data'))
    seen={};monkeypatch.setattr(startup.uvicorn,'run',lambda app,**opts:seen.update(opts))
    mask=os.umask(0o077)
    try: yield seen
    finally: os.umask(mask)


def test_local_startup(launch):
    startup.main(['--port','9443'])
    assert launch['host']=='127.0.0.1' and launch['port']==9443
    assert os.environ['BLACKTREE_ORIGIN']=='https://localhost:9443'
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(launch['ssl_certfile'],launch['ssl_keyfile'])


def test_custom_startup(launch,tmp_path,monkeypatch):
    cert,key=tmp_path/'cert.pem',tmp_path/'key.pem'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=test','-keyout',key,'-out',cert],check=True,capture_output=True)
    monkeypatch.setenv('BLACKTREE_PORT','8123');monkeypatch.setenv('BLACKTREE_TLS_CERT',str(cert));monkeypatch.setenv('BLACKTREE_TLS_KEY',str(key))
    startup.main(['--ip','::','--port','9443','--origin','https://paper.example:443/'])
    assert launch['host']=='::' and launch['port']==9443 and launch['ssl_certfile']==str(cert)
    assert os.environ['BLACKTREE_ORIGIN']=='https://paper.example' and not (tmp_path/'data').exists()


@pytest.mark.parametrize('args',[['--key','key.pem'],['--cert','cert.pem'],['--port','65536'],['--port','abc'],['--origin','http://example.test'],['--origin','https://example.test/callback'],['--cert','missing','--key','missing']])
def test_bad_startup(launch,args):
    with pytest.raises(SystemExit) as exc: startup.main(args)
    assert exc.value.code==2 and not launch