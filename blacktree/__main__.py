import os
import subprocess
from pathlib import Path

import uvicorn


def main():
    os.umask(0o077)
    d = Path(os.getenv('BLACKTREE_HOME', '.blacktree'))/'tls'
    d.mkdir(parents=True, exist_ok=True)
    cert, key = d/'localhost.crt', d/'localhost.key'
    if not cert.exists() or not key.exists():
        subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','365','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost,IP:127.0.0.1','-keyout',key,'-out',cert],check=True)
    uvicorn.run('blacktree.server:app', host=os.getenv('BLACKTREE_HOST','127.0.0.1'), port=int(os.getenv('BLACKTREE_PORT','8443')), ssl_keyfile=os.getenv('BLACKTREE_TLS_KEY',key), ssl_certfile=os.getenv('BLACKTREE_TLS_CERT',cert),access_log=False)


if __name__ == '__main__':
    main()