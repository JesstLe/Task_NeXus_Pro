"""Continue Phase23 through reviewed NAND64 and two-byte literal effects."""
import argparse
from named_recipe_engine import run_stage
from mixed_width_model import recognize_mixed,recipe_specs


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-steps',type=int,default=256)
    args=parser.parse_args()
    run_stage('phase24','core-follow','core-mixed',recognize_mixed,recipe_specs(),
              ['named_recipe_engine.py','mixed_width_model.py','mixed_width_probe.py'],args.max_steps)


if __name__=='__main__':main()
