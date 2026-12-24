"""Check exact staged bytes without reading private data or echoing matches."""

import hashlib
import re
import subprocess
import sys

MANIFEST = b"PUBLIC.sha256"
ARCHIVED = {
    b"Plan.html": "8ae94a7d00b18b5c78a4734dbf128c86cd250c46e7c9e741fed3c507e3311210",
    b"LICENSE": "2d13f29324d3bb0649c67461937c0a1813ba4b4ffc3abf4b67b6ae0929e3f62b",
    b"Plan.pdf": "3a975a0c1252ac35b30e95a9739c2537bc606c8382e14286a2123e5281fb03a2",
    b"Design.pdf": "80ab97df6b12a9b3f35fd72cb9b9e5ddc94e6307abeb6b6d3b508e22675029b3",
}
EXAMPLES = {
    b"tests/build_up_examples.json": "8aed4fb98563bb1136d9cae34f44e1aa2ed8c3a9fbb1d95601c1ab3fc66d9161",
    b"tests/held_examples.json": "5eef59dbed9bbe4d0038e857fd74aa58be283f673bc664fda8733d7660beb860",
    b"tests/book_examples.json": "865f6f4c996e477ec6bb0b35ae3476a9ecb37f75baa149f190fc619481264fa6",
    b"tests/book_combined_examples.json": "aeb167b51a4cd7391424fe26f8fdf7d87bb7a4ff107af41bde0897f35cc70b63",
    b"tests/pricing_examples.json": "b315d13787013cdf990be1386ca4e1886f3cbbf1b86fc121f738e1e8278ad848",
    b"tests/loss_examples.json": "6694ce6204269cc5d8b9e8acb016a74a863b3a399f37ce30cc5552d1a438a24c",
    b"tests/room_examples.json": "9c28c8c1ba4e1d5277bf4442c442f7723a45d8ed6cbd3c1b886f91aacd563dd1",
    b"tests/identity_examples.json": "324a5e6a4e377ed52f2fdfefd662669d1a2949a153949474e5f15d1480344e9f",
    b"tests/record_examples.json": "50f1fc1dc38409e8448f4894c63e1e2c2a562bb1ee572d7a35d8125b11f001e4",
    b"tests/part_examples.json": "da01fa112f14bb86a1d0b2c4c5f6ff4f06d94045061550a31b778dd26e410e14",
    b"tests/progress_examples.json": "89e7f17656fa0e67ce910fe96fdd816336a5f56061a7b7a75fcd2b53c09f4faa",
    b"tests/measure_examples.json": "abe7ddd18843f4ea93eca2929b35976dfc4c6c55df87fb878557f06d05f58ac6",
    b"tests/score_examples.json": "586f723588a35305cac00d2d0adbb225261dfc90518a30bbaa65d20a8408082e",
    b"tests/score_person_examples.json": "d9deb2f33aafdea420a6f7ef39f545584beb4a9a0ecd7847e35d14cf4e00419d",
    b"tests/reality_examples.json": "8503d34c32c5e43458e1430d9be552d91269ccac79d25dc31a6d5663dfe67aad",
    b"tests/pay_basis_examples.json": "9434c81ebde06d57821385f27932fc355ac4d8c3cf3b0f776a9f822c92e85189",
    b"tests/alignment_examples.json": "25307ccd49d1bde925568c5d30bf62e0878ae8b4e4055ccf407a730fd453100b",
    b"tests/alignment_round2_examples.json": "de0de5a9d248dc1b1c28a2d37304e284c1882034509ba59e30b77e87f8a5648f",
    b"tests/spot_level_examples.json": "3537e1946d0d0227ee46a380e22da405e88e716a30e7a64522ad60de5e47dc3a",
    b"tests/rule_question_examples.json": "8ece35a3fc9e5d0293c7665c040b193bf9ddce7d9e5ba42ff8d06cbfbddae619",
    b"tests/command_examples.json": "6bef401163230b112967bbbb5dd58b0a884f9a4832392bee7afda5a83b3428f0",
    b"tests/small_change_examples.json": "ffbb70b622274f74bad464771a85730f0f45c93e0d9b07f2959328e3efd441bb",
    b"tests/command_inputs/s01_v17.json": "0e28c9cdcd53aef475d7a06b9b9021e1f1d754fc9b664def6e4161b74bbd4325",
    b"tests/command_inputs/s02_v14.json": "31829e2f3ed5ce22cde57c3b3e0f76f0b2c0e0a9ec7ff2d4099dccd09309aa13",
}
PATH = re.compile(rb"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*")
MARKERS = re.compile(
    r"\b[\w.-]+[ \t]+(?:ltd|inc|llc|corp|(?!(?-i:limited\s+to\b))limited|incorporated)\b"
    r"|\b[\w.-]+[ \t]+co\b(?!-)"
    r"|\b(?:town|city|municipality|county|village|district)\s+of\s+\w"
    r"|\b(?:rf[pqt]|itb|itt|tender|bid|solicitation)\s*(?:no\.?|number)?\s*[-:#_]?[ \t]*[a-z]*[-_]?\d{3,}"
    r"|\b[A-Z]{2,10}[-_]20\d{2}[-_]\d+"
    r"|[\w.+-]+@[\w.-]+\.\w+"
    r"|^(?:[\w -]+[,\t;])*(?:hourly[ _]|unit[ _])?(?:rate|price|wage)s?(?:[,\t;][\w -]+)*$"
    r"|^[ \t]*\|(?:[^\n|]*\|)*[ \t]*(?:(?:hourly[ _]|unit[ _])?(?:rate|wage)|unit[ _]price)s?[ \t]*\|"
    r"|/(?:Users|home)/[\w.-]+/",
    re.IGNORECASE | re.MULTILINE,
)


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def staged_files():
    entries = []
    for entry in git("ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        mode, oid, stage = meta.split()
        if mode != b"100644" or stage != b"0" or not PATH.fullmatch(path):
            raise ValueError("unsupported entry")
        entries.append((path, oid))

    # Read staged bytes by object ID. One request at a time bounds the pipe
    # buffers and lets binary blobs contain newlines or header-like text.
    files = {}
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as batch:
        for path, oid in entries:
            batch.stdin.write(oid + b"\n")
            batch.stdin.flush()
            actual, kind, size = batch.stdout.readline().split()
            if actual != oid or kind != b"blob" or not size.isdigit():
                raise ValueError("unexpected object")
            files[path] = batch.stdout.read(int(size))
            if len(files[path]) != int(size) or batch.stdout.read(1) != b"\n":
                raise ValueError("incomplete object")
        batch.stdin.close()
        if batch.wait():
            raise ValueError("could not read staged objects")
    return files


def check(files):
    manifest = files.pop(MANIFEST, None)
    if not manifest or not files:
        return False
    expected = []
    for name, data in files.items():
        digest = hashlib.sha256(data).hexdigest()
        expected.append(digest.encode() + b"  " + name + b"\n")
        if name in ARCHIVED:
            if digest != ARCHIVED[name]:
                return False
            continue
        if name in EXAMPLES:
            if digest != EXAMPLES[name]:
                return False
        elif not name.endswith(
            (b".py", b".md", b".html", b".yml", b".yaml", b".gitignore")
        ) and name not in (b"tests/section_p.json", b"tests/progress.mjs",
                           b"room/identity.mjs", b"tests/identity.test.mjs",
                           b"room/access.mjs", b"room/local.mjs", b"room/page.mjs",
                           b"room/schema.sql", b"room/worker.mjs", b"tests/room.test.mjs",
                           b"room/002_parts.sql", b"room/command.mjs", b"room/parts.mjs",
                           b"room/setup.mjs", b"tests/page_dom.mjs", b"tests/parts_harness.mjs",
                           b"tests/part_examples.test.mjs", b"tests/parts.test.mjs",
                           b"rules/measuring_defaults.json", b"rules/standard_items.json",
                           b"rules/lump_sum_parts.json"):
            return False
        if b"\0" in data or MARKERS.search(data.decode("utf-8")) or MARKERS.search(name.decode()):
            return False
    return sorted(expected) == sorted(manifest.splitlines(keepends=True))


if __name__ == "__main__":
    try:
        ok = check(staged_files())
    except (OSError, ValueError, subprocess.CalledProcessError):
        ok = False
    if not ok:
        sys.exit("Public file check failed. Review staged paths and contents before publishing.")
