import argparse
import os
import ssl
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn


def local_tls():
    d = Path(os.getenv('BLACKTREE_HOME', '.blacktree'))/'tls'
    d.mkdir(parents=True, exist_ok=True)
    cert, key = d/'localhost.crt', d/'localhost.key'
    if not cert.exists() or not key.exists():
        subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','365','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost,IP:127.0.0.1','-keyout',key,'-out',cert],check=True)
    return cert,key


def main(argv=None):
    parser=argparse.ArgumentParser(description='Start the BlackTree HTTPS workspace.')
    parser.add_argument('--host','--ip',default=os.getenv('BLACKTREE_HOST','127.0.0.1'),help='Bind IP address or hostname (default: 127.0.0.1)')
    parser.add_argument('--port',type=int,default=os.getenv('BLACKTREE_PORT','8443'),help='HTTPS listening port (default: 8443)')
    parser.add_argument('--origin',default=os.getenv('BLACKTREE_ORIGIN'),help='Public HTTPS origin for browser requests and GitHub OAuth')
    parser.add_argument('--cert','--ssl-certfile',type=Path,default=os.getenv('BLACKTREE_TLS_CERT'),help='PEM certificate file, including intermediate certificates')
    parser.add_argument('--key','--ssl-keyfile',type=Path,default=os.getenv('BLACKTREE_TLS_KEY'),help='Matching unencrypted PEM private key file')
    args=parser.parse_args(argv)
    if not 1<=args.port<=65535: parser.error('port must be between 1 and 65535')
    if bool(args.cert)!=bool(args.key): parser.error('supply both --cert and --key')
    host=args.host
    name='localhost' if host in ('127.0.0.1','0.0.0.0','::','::1') else host
    if ':' in name: name=f'[{name}]'
    try:
        url=urlsplit(args.origin or f'https://{name}:{args.port}')
        if (url.scheme!='https' or not url.hostname or url.username is not None or url.password is not None
                or url.path not in ('','/') or url.query or url.fragment or url.port==0):
            raise ValueError('expected an HTTPS origin without credentials, path, query or fragment')
        hostname=url.hostname if ':' not in url.hostname else f'[{url.hostname}]'
        origin='https://'+hostname+(f':{url.port}' if url.port not in (443,None) else '')
    except ValueError as exc: parser.error(f'invalid origin: {exc}')

    os.umask(0o077)
    try:
        cert,key=(args.cert.expanduser(),args.key.expanduser()) if args.cert else local_tls()
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cert,key,password=lambda:'')
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        parser.error(f'cannot load TLS certificate/key: {exc}')
    os.environ['BLACKTREE_ORIGIN']=origin  # Read when uvicorn imports the app.
    uvicorn.run('blacktree.server:app',host=host,port=args.port,ssl_keyfile=str(key),ssl_certfile=str(cert),access_log=False)


if __name__ == '__main__':
    main()