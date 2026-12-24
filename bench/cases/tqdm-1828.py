from tqdm.contrib.concurrent import thread_map


def work(x):
    return x * 2


def test_thread_map_accepts_iterable_without_length():
    items = (i for i in range(10))  # a generator: length_hint() is unknown
    assert list(thread_map(work, items, disable=True)) == [i * 2 for i in range(10)]
