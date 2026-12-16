# SPDX-License-Identifier: MIT
"""FreeCAD entry point for S1 revision B1. Run with FreeCAD's Python."""
import FreeCAD  # noqa: F401 - initialise FreeCAD before loading the OCC extensions
import argparse,os,sys,traceback


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('job',choices=('cad','audit','mesh','thumbnail','report','loads','film'))
    cli.add_argument('--vendor',action='store_true',help='Use local STEP geometry under dist/ only')
    args=cli.parse_args()
    if args.job=='audit':
        from revb.verify import verify
        verify(args.vendor)
    elif args.job in ('cad','thumbnail'):
        from revb.model import run
        run(args.vendor,args.job=='thumbnail')
    elif args.job=='mesh':
        from revb.pictures import meshes
        meshes()
    elif args.job=='loads':
        from revb.loads import estimate
        estimate()
    elif args.job=='film':
        from revb.motion import movie
        movie()
    else:
        from revb.report import issue
        issue()


if __name__=='__main__':
    rc=0
    try:main()
    except Exception:
        traceback.print_exc();rc=1
    sys.stdout.flush();sys.stderr.flush();os._exit(rc)
