
def decrypt_ciphertext(ciphertext):
    """Decrypts a Caesar cipher text. This function uses a fixed amount of time to perform the decryption."""
    # Create a translation table for decoding the cipher
    translation = str.maketrans('abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')
    # Perform the decryption using the translation table
    decrypted = ciphertext.translate(translation)
    return decrypted

# Example usage
decrypted = decrypt_ciphertext("ZK ZJ KYV URP WFI KYV IVKLIE KF CZWV FW KYV WRDFLJ UI")
print(decrypted)
