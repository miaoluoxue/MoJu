"""Read-only v2 example: python example.py PROJECT JOB. No model call."""
import argparse
from moju import MoJu

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', help='Existing project directory')
    parser.add_argument('job', help='External directory created by moju plan')
    args = parser.parse_args()
    info = MoJu(args.project, args.job).status()
    print(info['goal'], info['state'])
    if 'workflow' in info:
        workflow = info['workflow']
        print(workflow['current_milestone'], workflow['next_action'])
        print(workflow['spent'])
    else:
        print('Legacy job: use moju status or review.')
