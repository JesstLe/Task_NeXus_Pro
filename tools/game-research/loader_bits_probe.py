"""Continue the seven Phase31 terminal states using fixed reviewed effects."""
from pathlib import Path
import argparse
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).parent))
from loader_consumers_engine import run_stage
from loader_consumers_probe import prepare_cases
from loader_bits_model import recognize_following,recipe_specs


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--max-steps',type=int,default=256);args=ap.parse_args()
    run_stage('phase32','core-loader-consumers','core-loader-bits',recognize_following,recipe_specs(),
              ['loader_bits_model.py','loader_bitlogic_model.py','loader_word_model.py','loader_bits_access_model.py','loader_bits_probe.py'],args.max_steps,prepare_cases)


if __name__=='__main__':main()
