
def reverse(lst):
    return [lst[i] for i in range(len(lst)-1, -1, -1)] + [lst[0]]
