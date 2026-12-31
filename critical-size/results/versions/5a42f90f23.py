
def convert_to_base(number, target_base):
    if target_base > 10:
        if number >= 9:
            return "a" + convert_to_base(number // 9, target_base)
        else:
            return str(number)
    else:
        return str(number)
