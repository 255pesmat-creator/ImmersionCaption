"""Japanese reading normalization shared by dictionary and captions."""
KANA = str.maketrans({i: i - 96 for i in range(0x30A1, 0x30F7)})
