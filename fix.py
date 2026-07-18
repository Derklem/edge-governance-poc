import pathlib

def fix(path_str, old, new):
    p = pathlib.Path(path_str)
    p.write_text(p.read_text().replace(old, new))

fix("tests/boundary/test_policy.py", '"payload": {"record_id": "REC_000000000001"}', '"payload": {"record_id": "REC_000000000001", "content": {}}')
fix("tests/boundary/test_writer.py", '"payload": {"record_id": "REC_000000000003"}', '"payload": {"record_id": "REC_000000000003", "content": {}}')
