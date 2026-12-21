"""Sum integer cents for each sorted restaurant key; also safe as a combiner."""
import itertools
import sys


def main():
    records = (line.rstrip('\n').split('\t', 1) for line in sys.stdin)
    for key, group in itertools.groupby(records, key=lambda pair: pair[0]):
        print(f'{key}\t{sum(int(value) for _, value in group)}')


if __name__ == '__main__':
    main()
