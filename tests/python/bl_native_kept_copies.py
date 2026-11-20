# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""A document from an older Blender release is never rewritten without a kept copy (ROUND7 R7-22).

On the iPad a document is written without the person pressing Save (along the way, on leaving the
app, on closing it, before another opens), so a 5.1 document opened in the 5.3 app would become a
5.3 file with no copy left. The rule's decision is in `wm_apple_ios_keep.hh`, free of Blender's
headers: this test builds it alone with clang and runs it over its cases. Then it sweeps the
sources, so a writer that does not pass the one gate fails here:

- Blender writes a `.blend` file in one function, `BLO_write_file`, which asks
  `BLO_write_file_replace_check` before anything else; `BLO_write_file_impl` is called from there
  only; `BLO_write_file_mem` writes to memory. Every caller of `BLO_write_file` (and of the
  partial writer above it) is listed below with what it writes; a new one fails until it is.
- On the iPad that check is the gate, `wm_apple_ios_keep_before_replacing`, set at start-up.
- The document's own write goes to a file beside it that iOS then moves over the document, so
  Blender's writer never sees the document's path: `WM_apple_ios_document_write` asks the gate
  for the document's own file first, and is called from `writeContents` only, which every save
  (Save, along the way, leaving the app, closing, opening another, Save As and Share) ends in
  (`tests/ios/test_document_safety.py` holds that list).
- The one place outside Blender's writer that replaces a document's file is listed with why.
- "Older" is decided in one place; nothing prunes the kept copies.
"""
import os
import re
import shutil
import subprocess
import tempfile

checks = []


def check(ok, name):
    assert ok, name
    checks.append(name)


ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SOURCE = os.path.join(ROOT, "source")
WM = os.path.join(SOURCE, "blender", "windowmanager")
HEADER = os.path.join(WM, "intern", "wm_apple_ios_keep.hh")
DOC = os.path.join(WM, "intern", "wm_apple_ios_document.cc")
BDOC = os.path.join(WM, "apple_ios", "wm_apple_ios_blend_document.mm")
LAUNCH = os.path.join(WM, "apple_ios", "wm_apple_ios_launcher.mm")
WRITEFILE = os.path.join(SOURCE, "blender", "blenloader", "intern", "writefile.cc")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def body(text, signature):
    """The body of the definition starting with `signature` (a C++ or Objective-C one)."""
    start = text.index(signature)
    brace = text.index("{", start)
    while ";" in text[start:brace]:  # A declaration, not the definition.
        start = text.index(signature, start + 1)
        brace = text.index("{", start)
    depth = 0
    for i in range(brace, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[brace + 1:i]
    raise AssertionError("unbalanced: " + signature)


# --- 1. The decision, built alone and run. ---

version_h = read(os.path.join(SOURCE, "blender", "blenkernel", "BKE_blender_version.h"))
APP = int(re.search(r"#define BLENDER_VERSION (\d+)", version_h).group(1))

CASES = [
    # file version, app version, shipped template, kept same -> action
    (501, 503, False, False, "Copy"),
    (501, 503, False, True, "Kept"),
    (501, 503, True, False, "Shipped"),
    (502, 503, False, False, "Copy"),
    (402, 503, False, False, "Copy"),
    (280, 503, False, False, "Copy"),
    (503, 503, False, False, "Write"),    # The same release: a later patch writes 503 too.
    (504, 503, False, False, "Write"),    # Newer: the held document's question, not this rule.
    (0, 503, False, False, "Write"),      # No header read: not older.
]
NAMES = [
    ("Scene", 501, 1, "Scene (Blender 5.1).blend"),
    ("Scene", 501, 2, "Scene (Blender 5.1) 2.blend"),
    ("My Robot v2", 402, 1, "My Robot v2 (Blender 4.2).blend"),
]

compiler = shutil.which("clang++") or shutil.which("c++")
check(compiler is not None, "a C++ compiler builds the decision alone")
driver = ['#include "%s"' % HEADER, "#include <cstdio>",
          "using namespace blender::wm::apple_ios;",
          'static const char *name(KeepAction a) { switch (a) { case KeepAction::Write: return "Write"; '
          'case KeepAction::Shipped: return "Shipped"; case KeepAction::Kept: return "Kept"; '
          'case KeepAction::Copy: return "Copy"; } return "?"; }',
          "int main() {"]
for file_version, app_version, shipped, same, _expected in CASES:
    driver.append('  { KeepFacts f; f.file_version = %d; f.app_version = %d; f.shipped_template = %s; '
                  'f.kept_same = %s; printf("%%s\\n", name(keep_decide(f))); }'
                  % (file_version, app_version, "true" if shipped else "false", "true" if same else "false"))
for stem, version, number, _expected in NAMES:
    driver.append('  printf("%%s\\n", keep_copy_name("%s", %d, %d).c_str());' % (stem, version, number))
driver.append('  printf("%u %u %u\\n", keep_document_key("/var/mobile/Containers/Data/Application/AAA/Documents/a.blend", "AAA"), '
              'keep_document_key("/private/var/mobile/Containers/Data/Application/BBB/Documents/a.blend", "BBB"), '
              'keep_document_key("/private/var/mobile/Containers/Data/Application/BBB/Documents/Sub/a.blend", "BBB"));')
driver.append("  return 0; }")
with tempfile.TemporaryDirectory() as directory:
    source = os.path.join(directory, "keep.cc")
    binary = os.path.join(directory, "keep")
    with open(source, "w") as f:
        f.write("\n".join(driver))
    subprocess.run([compiler, "-std=c++17", "-o", binary, source], check=True)
    lines = subprocess.run([binary], check=True, capture_output=True, text=True).stdout.splitlines()

for (file_version, app_version, shipped, same, expected), got in zip(CASES, lines):
    check(got == expected, "keep_decide(%d, %d, template %s, kept %s) is %s (got %s)"
          % (file_version, app_version, shipped, same, expected, got))
for (stem, version, number, expected), got in zip(NAMES, lines[len(CASES):]):
    check(got == expected, "the kept copy of %s from %d is named %r (got %r)" % (stem, version, expected, got))
keys = lines[len(CASES) + len(NAMES)].split()
check(keys[0] == keys[1], "a document keeps its key when the app's folder is renamed by an install")
check(keys[1] != keys[2], "two documents of the same name in different folders have different keys")
check(APP == 503 or APP > 503, "the app's release is read from BKE_blender_version.h (%d)" % APP)

# --- 2. Blender's writer asks the gate before it writes. ---

writefile = read(WRITEFILE)
blo_write = body(writefile, "bool BLO_write_file(Main *mainvar,")
check(blo_write.lstrip().startswith("/* Before anything is written") and
      blo_write.index("BLO_write_file_replace_check(filepath, reports)") < blo_write.index("BLO_write_file_impl("),
      "BLO_write_file asks BLO_write_file_replace_check before it writes")

impl_calls, write_calls = [], []
for folder, _dirs, files in os.walk(SOURCE):
    for name in files:
        if not name.endswith((".cc", ".c", ".mm", ".cpp")):
            continue
        path = os.path.join(folder, name)
        try:
            text = read(path)
        except UnicodeDecodeError:
            continue
        relative = os.path.relpath(path, ROOT)
        for match in re.finditer(r"\bBLO_write_file_impl\(", text):
            impl_calls.append(relative)
        for match in re.finditer(r"\bBLO_write_file\(", text):
            line = text[text.rfind("\n", 0, match.start()) + 1:text.find("\n", match.start())]
            if line.startswith("bool BLO_write_file(") or line.startswith("extern bool BLO_write_file("):
                continue
            # The function around it: the last line at column 0 that opens a definition.
            head = text[:match.start()]
            holder = None
            for definition in re.finditer(r"^(?:static |inline )?[A-Za-z_][\w:<>*& ]*?\b([\w:~]+)\(", head, re.M):
                holder = definition.group(1)
            write_calls.append((relative, holder))

check(sorted(set(impl_calls)) == ["source/blender/blenloader/intern/writefile.cc"] and
      len(impl_calls) == 3, "BLO_write_file_impl is reached only through BLO_write_file (%s)" % impl_calls)

# Every caller of Blender's writer, with what it writes. All pass the gate through the check; the
# reason says whether it can be a document's file.
WRITERS = {
    ("source/blender/windowmanager/intern/wm_files.cc", "wm_file_write"):
        "the main file: Save and Save As by Blender's operators and scripts, and the document's "
        "own write to the file iOS moves into place (the gate is asked for the document first)",
    ("source/blender/windowmanager/intern/wm_files.cc", "WM_autosave_write"):
        "the auto-save, in the app's Library (an app store: not a document)",
    ("source/blender/windowmanager/intern/wm_files.cc", "write_crash_blend"):
        "`<name>_crash.blend` beside the document after a crash: a new file, which the gate "
        "passes as any; never the document's own",
    ("source/blender/windowmanager/intern/wm_files.cc", "wm_homefile_write_exec"):
        "the start-up file, in the app's Library",
    ("source/blender/windowmanager/intern/wm_init_exit.cc", "WM_exit_ex"):
        "quit.blend, in Blender's temporary folder (an app store)",
    ("source/blender/blenkernel/intern/blender_undo.cc", "BKE_memfile_undo_encode"):
        "global undo written to disk when asked, in Blender's temporary folder",
    ("source/blender/blenkernel/intern/blendfile.cc", "BKE_blendfile_userdef_write"):
        "the preferences, in the app's Library",
    ("source/blender/blenkernel/intern/blendfile.cc", "PartialWriteContext::write_impl"):
        "a part of the data (bpy.data.libraries.write, the copy buffers, asset files): wherever its "
        "caller names, a document's file included, so the gate sees it like any write",
}
found = set(write_calls)
unknown = sorted(found - set(WRITERS))
stale = sorted(set(WRITERS) - found)
if unknown or stale:
    print("BLO_write_file callers found:", sorted(found))
check(not unknown, "every caller of BLO_write_file is known, with what it writes (new: %s)" % unknown)
check(not stale, "every listed caller of BLO_write_file still exists (gone: %s)" % stale)

# --- 3. On the iPad the check is the gate, set as the app starts. ---

doc = read(DOC)
ensure = body(doc, "void WM_apple_ios_autosave_ensure()")
check("BLO_write_file_replace_check = keep_replace_check;" in ensure,
      "the iPad sets Blender's write check to the kept copies' gate at start-up")
check("wm_apple_ios_keep_before_replacing(filepath, reason)" in body(doc, "static bool keep_replace_check("),
      "the write check is the one gate")
files_cc = read(os.path.join(WM, "intern", "wm_files.cc"))
check("WM_apple_ios_autosave_ensure();" in files_cc, "start-up calls WM_apple_ios_autosave_ensure")

# --- 4. The document's own write asks the gate for the document's file first. ---

write = body(doc, "wmDocumentWrite WM_apple_ios_document_write(")
check(write.index("wm_apple_ios_keep_before_replacing(document_path.c_str(), r_error)") <
      write.index("wm_document_write(C, filepath, preview, r_error)"),
      "the document's write asks the gate for its own file before anything is written")
check(write.index("keep_failed_autosave(C, r_error);") < write.index("return wmDocumentWrite::NotKept;"),
      "without a copy the work goes into the auto-save and nothing is written")
bdoc = read(BDOC)
callers = [m.start() for m in re.finditer(r"WM_apple_ios_document_write\(\s*C,", bdoc)]
check(len(callers) == 1 and callers[0] > bdoc.index("- (BOOL)writeContents:(id)contents"),
      "writeContents is the one caller of the document's write")
contents = body(bdoc, "- (BOOL)writeContents:(id)contents")
check("wmDocumentWrite::NotKept" in contents and 'outcome = @"notkept";' in contents,
      "writeContents says a write not made for want of a copy")
outcome = body(bdoc, "- (void)writeOutcome:(NSString *)outcome")
check("[self keepFailed:reason]" in outcome, "a write not made for want of a copy reaches the failure path")
keep_failed = body(bdoc, "- (void)keepFailed:(NSString *)reason")
check("presentProblem:" in keep_failed and "_keepWaivable = YES;" in keep_failed,
      "Save says why no copy could be kept, and asks (Save Without a Copy)")
problem = body(bdoc, "- (void)presentProblem:(NSString *)title")
check("WM_apple_ios_document_keep_waive()" in problem and "Save Without a Copy" in problem,
      "Save Without a Copy waives the copy once, then saves")
recovered = body(bdoc, "- (void)presentRecovered")
check("_keepFailed" in recovered, "the next open says the work was left in the auto-save, and why")

# The one other place that replaces a document's file: bytes as they were, never Blender's writer.
REPLACERS = {
    "restoreOpeningVersionAsking": "File › Restore Version from Opening (and its check step): the document's own bytes as it "
                             "opened (a clone), never a newer Blender's writing",
}
launch = read(LAUNCH)
replacers = set()
for path in [BDOC, LAUNCH] + [os.path.join(WM, "apple_ios", "swift", n)
                              for n in os.listdir(os.path.join(WM, "apple_ios", "swift")) if n.endswith(".swift")]:
    text = read(path)
    for match in re.finditer(r"replaceItemAtURL|replaceItemAt\(|\.replaceItem\(", text):
        head = text[:match.start()]
        methods = list(re.finditer(r"^- \(\w+\)(\w+)", head, re.M))
        replacers.add(methods[-1].group(1) if methods else os.path.basename(path))
check(replacers == set(REPLACERS), "every replacement of a document's file outside Blender's writer is "
                                   "known (%s)" % sorted(replacers))

# --- 5. "Older" is decided in one place; the notice; nothing prunes the copies. ---

header = read(HEADER)
check(len(re.findall(r"keep_release_older\(", header)) == 2, "keep_decide alone decides with keep_release_older")
check(len(re.findall(r"keep_decide\(", doc)) == 1 and len(re.findall(r"keep_release_older\(", doc)) == 1,
      "the document code decides once, in keep_state")
check(len(re.findall(r"keep_state\(", doc)) == 3, "the gate and the open's notice ask the same keep_state")
open_doc = body(doc, "bool WM_apple_ios_document_open(")
check("keep_notice(filepath, r_opened);" in open_doc, "the open tells an older release's document")
notice = body(doc, "static void keep_notice(")
check("WM_native_ui_session_log(" in notice, "one session-log line at the open")
check("kept copy made: Kept copies/" in body(doc, "static bool keep_copy("), "one session-log line at the copy")
status = body(bdoc, "- (NSString *)status")
check("Last saved by Blender %@: a copy is kept" in status and status.index("self.held") < status.index("_olderRelease"),
      "the header line where \"Saved by a newer Blender\" shows says the older case")
check("Saved by a newer Blender (" in doc, "the newer case is unchanged")
copy = body(doc, "static bool keep_copy(")
check("keep_files_equal(filepath, partial.c_str())" in copy and "BLI_exists(target.c_str())" in copy,
      "the copy is checked byte for byte and never overwrites an earlier one")
deletes = re.findall(r"BLI_delete\(([^,]+),", copy)
check(deletes and all(d.strip() == "partial.c_str()" for d in deletes), "the gate deletes only its own partial copy")
for name in ("wm_autosave_prune", "wm_temp_prune"):
    pruned = body(doc, "static void %s()" % name)
    check("Documents" not in pruned and "keep_folder" not in pruned, "%s never reaches the kept copies" % name)
check(doc.count("keep_folder()") == 4 and "Kept copies" not in launch,
      "the kept copies' folder is used by the gate alone; the launcher never touches it")
step = body(doc, "std::string WM_apple_ios_document_check_step(")
check(step.index('BLI_getenv("PLATYPUS_SCRATCH_DOCUMENT") == nullptr') < step.index('"keepfail on"'),
      "the failure switch is a check launch's only")

print("%d checks passed" % len(checks))
