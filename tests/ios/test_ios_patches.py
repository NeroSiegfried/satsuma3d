# SPDX-FileCopyrightText: 2026 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""The iOS patches of the library builder follow upstream's, never replace them (ROUND7 U2).

An iOS patch that *replaces* upstream's patch for the same library goes stale whenever upstream
edits its own: it keeps the old upstream part and misses the new (Embree, FFmpeg, OpenImageIO and
USD did, from 5.1.2 to 5.3.0). The contract:

1. A recipe (`build_files/build_environment/cmake/*.cmake`) applies on iOS every patch it applies on
   macOS, and the iOS patch after them. Read by evaluating the recipe's `if`/`elseif`/`else` for an
   iOS and for a macOS build. The recipes allowed to replace are named below with their reason.
2. An `*_ios*.diff` holds only the iOS part: none of its hunks repeats a hunk of a patch that the iOS
   build applies with it (same file, same removed and added lines, in order).
3. Every `*_ios*.diff` in `patches/` is used by a recipe, or named below as unused.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / 'build_files/build_environment'

# Recipes whose iOS patch still replaces upstream's: not in the app, their patches stand at Blender
# 5.1.2's versions (ROUND7 U2, written down, not redone).
REPLACING_ALLOWED = {
    'llvm.cmake': 'LLVM is not built for the iPad (no OSL, no ISPC in the app)',
    'osl.cmake': 'OSL is off in the app (WITH_CYCLES_OSL=OFF)',
    'usd.cmake': 'USD is off in the app (WITH_USD=OFF)',
}
# iOS patches no recipe applies.
UNUSED_ALLOWED = {
    'libb2_apple_ios.diff': 'no recipe has used it since Blender 5.1.2',
}

PATCH_REF = re.compile(r'(?:\$\{PATCH_DIR\}/|patches/)([A-Za-z0-9_.+-]+\.diff)')
IOS_PATCH = re.compile(r'_ios[a-z_]*\.diff$')

IOS = {'WITH_APPLE_CROSSPLATFORM': True, 'APPLE': True, 'UNIX': True, 'WIN32': False, 'MSVC': False,
       'BLENDER_PLATFORM_WINDOWS_ARM': False, 'BLENDER_PLATFORM_ARM': True, 'APPLE_TARGET_IOS': True}
MACOS = dict(IOS, WITH_APPLE_CROSSPLATFORM=False, APPLE_TARGET_IOS=False)


def _tokens(condition):
    return re.findall(r'\(|\)|"[^"]*"|[^\s()]+', condition)


def evaluate(condition, truths):
    """Three-valued: True, False or None (cannot tell). Knows NOT, AND, OR, parentheses, the names in
    `truths` and `CMAKE_SYSTEM_NAME STREQUAL "<name>"`; everything else is None."""
    tokens = _tokens(condition)
    position = 0

    def peek():
        return tokens[position] if position < len(tokens) else None

    def take():
        nonlocal position
        position += 1
        return tokens[position - 1]

    def primary():
        token = take()
        if token == '(':
            value = disjunction()
            if peek() == ')':
                take()
            return value
        if token == 'NOT':
            value = primary()
            return None if value is None else not value
        if peek() in ('STREQUAL', 'MATCHES', 'VERSION_LESS', 'VERSION_GREATER', 'EQUAL', 'LESS',
                      'GREATER', 'STRLESS', 'STRGREATER', 'VERSION_EQUAL'):
            operator, right = take(), take()
            if token == 'CMAKE_SYSTEM_NAME' and operator == 'STREQUAL':
                return right.strip('"') == 'iOS' if truths.get('WITH_APPLE_CROSSPLATFORM') else \
                    right.strip('"') == 'Darwin'
            return None
        return truths.get(token)

    def conjunction():
        value = primary()
        while peek() == 'AND':
            take()
            right = primary()
            value = False if False in (value, right) else (None if None in (value, right) else True)
        return value

    def disjunction():
        value = conjunction()
        while peek() == 'OR':
            take()
            right = conjunction()
            value = True if True in (value, right) else (None if None in (value, right) else False)
        return value

    return disjunction()


def statements(text):
    """(command, argument text, statement text) per CMake statement, comments removed."""
    lines = [re.sub(r'(^|\s)#.*$', '', line) for line in text.splitlines()]
    text = '\n'.join(lines)
    start = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(')
    position = 0
    while True:
        match = start.search(text, position)
        if not match:
            return
        depth, index = 1, match.end()
        while depth and index < len(text):
            depth += {'(': 1, ')': -1}.get(text[index], 0)
            index += 1
        position = index
        yield match.group(1).lower(), text[match.end():index - 1], text[match.start():index]


def patches_applied(recipe_text, truths):
    """Patch files a recipe references in branches that are not certainly skipped for `truths`."""
    found = []
    # Each frame: [this branch may run, an earlier branch in the chain certainly ran]
    stack = []

    def live():
        return all(frame[0] for frame in stack)

    for command, argument, whole in statements(recipe_text):
        if command == 'if':
            value = evaluate(argument, truths)
            stack.append([value is not False, value is True])
        elif command == 'elseif' and stack:
            value = evaluate(argument, truths)
            frame = stack[-1]
            frame[0] = not frame[1] and value is not False
            frame[1] = frame[1] or value is True
        elif command == 'else' and stack:
            frame = stack[-1]
            frame[0] = not frame[1]
        elif command == 'endif' and stack:
            stack.pop()
        elif live():
            found += [name for name in PATCH_REF.findall(whole) if name not in found]
    return found


def hunks(diff_text):
    """{file: [tuple of '-'/'+' lines]} for a unified diff, paths without their first component."""
    result, current, lines = {}, None, None
    for line in diff_text.splitlines():
        if line.startswith('+++ '):
            path = line[4:].split('\t')[0].strip()
            current = path.split('/', 1)[1] if '/' in path else path
            result.setdefault(current, [])
        elif line.startswith('@@') and current:
            lines = []
            result[current].append(lines)
        elif lines is not None and line[:1] in ('-', '+') and not line.startswith(('---', '+++')):
            lines.append(line.rstrip())
    return {path: [tuple(hunk) for hunk in found if hunk] for path, found in result.items()}


def repeated_hunks(ios_text, upstream_text):
    """The upstream hunks whose changed lines an iOS patch repeats, in order, in one of its hunks."""
    ios, upstream = hunks(ios_text), hunks(upstream_text)
    repeats = []
    for path, upstream_hunks in upstream.items():
        for upstream_hunk in upstream_hunks:
            for ios_hunk in ios.get(path, []):
                remaining = iter(ios_hunk)
                if all(line in remaining for line in upstream_hunk):
                    repeats.append((path, upstream_hunk[0]))
                    break
    return repeats


def recipes():
    for recipe in sorted((BUILDER / 'cmake').glob('*.cmake')):
        text = recipe.read_text(encoding='utf-8')
        if any(IOS_PATCH.search(name) for name in PATCH_REF.findall(text)):
            yield recipe, text


class IosPatchesFollowUpstream(unittest.TestCase):
    def test_no_recipe_drops_upstream_patch_on_ios(self):
        replacing = {}
        for recipe, text in recipes():
            dropped = set(patches_applied(text, MACOS)) - set(patches_applied(text, IOS))
            if dropped:
                replacing[recipe.name] = sorted(dropped)
        unexpected = {name: dropped for name, dropped in replacing.items() if name not in REPLACING_ALLOWED}
        self.assertEqual(unexpected, {}, 'these recipes apply their iOS patch in place of upstream\'s: '
                         'apply upstream\'s first, then a patch holding only the iOS part')
        self.assertEqual(sorted(replacing), sorted(REPLACING_ALLOWED),
                         'a recipe allowed to replace no longer does: take it off REPLACING_ALLOWED')

    def test_ios_patches_hold_only_the_ios_part(self):
        problems = []
        for recipe, text in recipes():
            applied = patches_applied(text, IOS)
            ios_patches = [name for name in applied if IOS_PATCH.search(name)]
            upstream = [name for name in applied if not IOS_PATCH.search(name)]
            for ios_name in ios_patches:
                ios_text = (BUILDER / 'patches' / ios_name).read_text(encoding='utf-8', errors='replace')
                for upstream_name in upstream:
                    upstream_file = BUILDER / 'patches' / upstream_name
                    if not upstream_file.is_file():
                        continue
                    for path, first in repeated_hunks(ios_text, upstream_file.read_text(encoding='utf-8', errors='replace')):
                        problems.append('%s: %s repeats %s\'s hunk in %s (%s)' %
                                        (recipe.name, ios_name, upstream_name, path, first))
        self.assertEqual(problems, [])

    def test_every_ios_patch_is_used(self):
        used = set()
        for _, text in recipes():
            used.update(name for name in PATCH_REF.findall(text) if IOS_PATCH.search(name))
        present = {path.name for path in (BUILDER / 'patches').glob('*.diff') if IOS_PATCH.search(path.name)}
        self.assertEqual(sorted(present - used), sorted(UNUSED_ALLOWED))
        self.assertEqual(sorted(used - present), [], 'a recipe names an iOS patch that does not exist')


class TheCheckItself(unittest.TestCase):
    """The checks above on made-up recipes and patches: they must catch what they are for."""

    UPSTREAM = ('--- a/CMakeLists.txt\n+++ b/CMakeLists.txt\n@@ -1,3 +1,3 @@\n a\n-old\n+new\n c\n'
                '--- a/src/x.c\n+++ b/src/x.c\n@@ -5,3 +5,4 @@\n p\n+added\n q\n')

    def test_replacing_recipe_is_seen(self):
        recipe = ('if(WITH_APPLE_CROSSPLATFORM)\n  set(P ${PATCH_DIR}/lib_ios.diff)\nelse()\n'
                  '  set(P ${PATCH_DIR}/lib.diff)\nendif()\n')
        self.assertEqual(patches_applied(recipe, MACOS), ['lib.diff'])
        self.assertEqual(patches_applied(recipe, IOS), ['lib_ios.diff'])

    def test_layered_recipe_is_not_flagged(self):
        recipe = ('set(P ${PATCH_DIR}/lib.diff)\nif(WITH_APPLE_CROSSPLATFORM)\n'
                  '  set(I && patch < ${PATCH_DIR}/lib_ios.diff)\nendif()\n'
                  'if(WIN32)\n  set(W ${PATCH_DIR}/lib_windows.diff)\nendif()\n')
        self.assertEqual(patches_applied(recipe, IOS), ['lib.diff', 'lib_ios.diff'])
        self.assertEqual(patches_applied(recipe, MACOS), ['lib.diff'])

    def test_elseif_chain(self):
        recipe = ('if(WIN32)\n  x(${PATCH_DIR}/w.diff)\nelseif(WITH_APPLE_CROSSPLATFORM)\n'
                  '  x(${PATCH_DIR}/a.diff ${PATCH_DIR}/a_ios.diff)\nelseif(APPLE)\n  x(${PATCH_DIR}/a.diff)\n'
                  'else()\n  x(${PATCH_DIR}/l.diff)\nendif()\n')
        self.assertEqual(patches_applied(recipe, IOS), ['a.diff', 'a_ios.diff'])
        self.assertEqual(patches_applied(recipe, MACOS), ['a.diff'])

    def test_repeated_hunk_is_seen(self):
        ios = ('--- a/CMakeLists.txt\n+++ b/CMakeLists.txt\n@@ -1,3 +1,3 @@\n a\n-old\n+new\n c\n'
               '--- a/ios.c\n+++ b/ios.c\n@@ -1,2 +1,3 @@\n a\n+ios\n b\n')
        self.assertEqual(repeated_hunks(ios, self.UPSTREAM), [('CMakeLists.txt', '-old')])

    def test_repeat_inside_a_bigger_hunk_is_seen(self):
        ios = ('--- x/src/x.c\n+++ y/src/x.c\n@@ -5,3 +5,5 @@\n p\n+added\n+ios only\n q\n')
        self.assertEqual(repeated_hunks(ios, self.UPSTREAM), [('src/x.c', '+added')])

    def test_editing_upstreams_line_is_not_a_repeat(self):
        # An iOS hunk may change a line upstream's patch added: that is not a repeat.
        ios = '--- a/src/x.c\n+++ b/src/x.c\n@@ -5,4 +5,4 @@\n p\n-added\n+added for ios\n q\n'
        self.assertEqual(repeated_hunks(ios, self.UPSTREAM), [])


if __name__ == '__main__':
    unittest.main()
