import math

def storage_tb(raw_tb, compression, replicas, growth, years, intermediate, buffer):
    """compression = retained fraction; intermediate/buffer = reserved fractions."""
    if raw_tb<=0 or not 0<compression<=1 or replicas<1 or years<0 or growth<=-1 or not 0<=intermediate<1 or not 0<=buffer<1:raise ValueError('invalid sizing inputs')
    return raw_tb*compression*replicas*(1+growth)**years/((1-intermediate)*(1-buffer))
def nodes(storage, disks, tb_per_disk):
    return math.ceil(storage/(disks*tb_per_disk))
