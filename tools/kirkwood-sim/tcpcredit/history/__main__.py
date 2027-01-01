from diagv3.observations import render
from . import report
import sys

if __name__ == '__main__':
    sys.stdout.buffer.write(render(report()))
