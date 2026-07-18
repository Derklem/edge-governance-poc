import pathlib

def fix(path_str, old, new):
    p = pathlib.Path(path_str)
    p.write_text(p.read_text().replace(old, new))

# Fix test_policy
fix("tests/boundary/test_policy.py", '"state_hash"', '"0"*64')
fix("tests/boundary/test_policy.py", '"LEDGER_20e4b8a7-96a1-4328-971c-4b5b7190d64e"', '"LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8"')
fix("tests/boundary/test_policy.py", "VerifiedStateSnapshot({}, '0'*64)", 'VerifiedStateSnapshot({}, "0"*64)')
fix("tests/boundary/test_policy.py", "VerifiedStateSnapshot(current_state, '0'*64)", 'VerifiedStateSnapshot(current_state, "0"*64)')
fix("tests/boundary/test_policy.py", "'0'*64", '("0"*64)')

# Fix test_writer
fix("tests/boundary/test_writer.py", '"LEDGER_20e4b8a7-96a1-4328-971c-4b5b7190d64e"', '"LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8"')
fix("tests/boundary/test_writer.py", '"stale_hash"', '("1"*64)')

# Fix test_hardening
fix("tests/boundary/test_hardening.py", '"LEDGER_20e4b8a7-96a1-4328-971c-4b5b7190d64e"', '"LEDGER_7f52b7f4-736e-41c2-935e-96beed911dc8"')
fix("tests/boundary/test_hardening.py", '"2f2e519e59d9cffbb74d2222384a3cffb95332f740a164b3ef1330368b63e9e1"', '("2"*64)')
