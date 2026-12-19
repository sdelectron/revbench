import sys,traceback
from study import *
with open('live/study.log','a',buffering=1) as f:
    sys.stderr=sys.stdout=f
    try:main()
    except BaseException:traceback.print_exc();raise
