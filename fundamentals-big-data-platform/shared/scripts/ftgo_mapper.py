"""Hadoop Streaming mapper for the synthetic, single-line FTGO CSV records."""
import csv
import sys


def main():
    for row in csv.reader(sys.stdin):
        if not row or row[0] == 'order_id':
            continue
        order_id, restaurant, customer, day, amount, status, minutes = row
        if status == 'DELIVERED':
            print(f'{int(restaurant)}\t{int(amount)}')


if __name__ == '__main__':
    main()
