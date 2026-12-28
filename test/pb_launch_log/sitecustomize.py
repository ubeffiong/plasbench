"""Not a test. Put this folder on PYTHONPATH and every Python program that starts writes one line (seconds it ran, its command) to $PB_LAUNCH_LOG.
Use: PB_LAUNCH_LOG=$HOME/launches.tsv PYTHONPATH=test/pb_launch_log python3 test/test_aggregate.py ; sort -rn $HOME/launches.tsv | head -20
It shows which program is slow on a computer where a test takes far longer than on another. It changes nothing else."""
import atexit, os, sys, time
_s = time.time()
def _w():
    try:
        with open(os.environ.get("PB_LAUNCH_LOG", "/tmp/pb_launch.tsv"), "a") as f:
            f.write("%.2f\t%s\n" % (time.time() - _s, " ".join(sys.argv)[:120]))
    except Exception:
        pass
atexit.register(_w)
