"""Exercise archive extraction/startup without downloading build dependencies."""
import hashlib
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import DEFAULT, patch
import build_package
from build_package import background_app


@unittest.skipIf(os.name == "nt", "Native Linux archive layout test")
class PackageTests(unittest.TestCase):
    def fixture(self, root):
        for name in ["LICENSE", "MechWarrior.ini", "setup-kit-settings.json", "docs/LICENSES/MIT.txt", "docs/NOTICE.md",
                     "docs/THIRD_PARTY_NOTICES.md", "sdl/LICENSE.txt", "sdl/src/hidapi/LICENSE-bsd.txt",
                     "data/rules/units.json", "data/ui/hub.json", "data/music/soundfont_programs.txt", "extern/re-kit/LICENSE",
                     "extern/re-kit/third_party/stb/LICENSE", "extern/re-kit/third_party/miniz/LICENSE",
                     "extern/re-kit/third_party/monocypher/LICENCE.md", "extern/re-kit/assets/OFL.txt",
                     "extern/TinySoundFont/LICENSE"]:
            file = root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("fixture")
        prefix = root / "deps/prefix"
        for name in ["libarchive-3.7.9/COPYING", "zlib-1.3.1/LICENSE", "xz-5.8.1/COPYING", "xz-5.8.1/COPYING.0BSD"]:
            (prefix / "share/licenses" / name).parent.mkdir(parents=True, exist_ok=True)
            (prefix / "share/licenses" / name).write_text("fixture licence")
        music = root / "data/music"
        for name in build_package.SOUNDFONT_LICENCES:
            (music / name).write_text("fixture licence")
        (root / "build/soundfont").mkdir(parents=True)
        (root / "build/soundfont" / build_package.SOUNDFONT).write_bytes(b"fixture bank")
        (music / "soundfont_subset.sha256").write_text(hashlib.sha256(b"fixture bank").hexdigest() + "  x\n")
        (root / "build/CMakeCache.txt").write_text(f"REKIT_LIBARCHIVE_LIB:FILEPATH={prefix / 'lib/libarchive.a'}\n"
                                                   f"REKIT_NOTICE_FILES:INTERNAL={root / 'extern/re-kit/assets/OFL.txt'}\n")
        # The kit's own tool writes the files' record (the real one: the record is checked in the package).
        tool = root / build_package.FILES_MANIFEST
        tool.parent.mkdir(parents=True, exist_ok=True)
        tool.write_bytes((Path(build_package.__file__).resolve().parents[1] / build_package.FILES_MANIFEST).read_bytes())
        exe = root / "build/mechwarrior"
        exe.write_text('#!/bin/sh\n[ "$1" = --help ] && { echo "Usage: mw1r [<game folder>]"; exit 0; }\nexit 2\n')
        exe.chmod(0o755)
        # SDL's build has the library with its links; the build copies the library itself beside the program.
        (root / "build/sdl3").mkdir()
        (root / "build/sdl3/libSDL3.so.0.2.0").write_bytes(b"fixture library")
        (root / "build/sdl3/libSDL3.so.0").symlink_to("libSDL3.so.0.2.0")
        (root / "build/sdl3/libSDL3.so").symlink_to("libSDL3.so.0")
        (root / "build/libSDL3.so.0.2.0").write_bytes(b"fixture library")

    def test_extracted_archive_starts_and_libraries_are_portable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            # The fixture's program answers nothing but --help: what it is asked is checked, on the extracted one.
            with patch.object(build_package, "run"), patch.object(build_package, "platform_name", return_value="linux-x86_64"), \
                    patch.object(build_package, "check_served_setup") as served:
                build_package.package(root, root / "build", root / "sdl", root / "dist", "v0.1.0-test")
            extracted = root / "dist/smoke/Mech1-v0.1.0-test-linux-x86_64"
            served.assert_called_once()
            self.assertTrue(os.path.samefile(served.call_args[0][0], extracted / "mw1r"))
            self.assertEqual([f.name for f in extracted.glob("libSDL3*")], ["libSDL3.so.0"])
            self.assertFalse((extracted / "libSDL3.so.0").is_symlink())
            self.assertEqual((extracted / "libSDL3.so.0").read_bytes(), b"fixture library")
            self.assertTrue(os.access(extracted / "mw1r", os.X_OK) and not (extracted / "mechwarrior").exists())
            self.assertEqual(subprocess.run([str(extracted / "mw1r"), "--help"], capture_output=True).returncode, 0)
            self.assertFalse([f for f in extracted.rglob("*") if any(n in f.name.lower() for n in build_package.REMOVED_LIBRARIES)])
            self.assertTrue((extracted / "licenses/stb-LICENSE").exists() and (extracted / "licenses/miniz-LICENSE").exists())
            self.assertTrue((extracted / "licenses/TinySoundFont-LICENSE").exists())
            self.assertTrue((extracted / "licenses/re-setup-kit-OFL.txt").exists())
            self.assertTrue((extracted / "licenses/monocypher-LICENCE.md").exists())
            record = (extracted / build_package.FILES_RECORD).read_text(encoding="utf-8")
            self.assertIn("  mw1r\n", record)
            self.assertIn("  data/rules/units.json\n", record)
            self.assertIn("  setup-kit-settings.json\n", record)  # the kit's settings beside the program, in the record
            self.assertNotIn(build_package.FILES_RECORD, record)
            self.assertTrue((extracted / "licenses/hidapi-LICENSE-bsd.txt").exists())
            for name in ["libarchive-COPYING", "zlib-LICENSE", "xz-COPYING", "xz-COPYING.0BSD"]:
                self.assertTrue((extracted / "licenses" / name).exists(), name)
            self.assertTrue((extracted / "data/rules/units.json").exists())
            self.assertTrue((extracted / "data/ui/hub.json").exists())
            self.assertEqual((extracted / "data/music" / build_package.SOUNDFONT).read_bytes(), b"fixture bank")
            for name in build_package.SOUNDFONT_LICENCES:
                self.assertTrue((extracted / "licenses" / name).exists(), name)
            self.assertEqual(len(list((root / "dist").glob("*.sha256"))), 1)

    def test_a_game_file_blocks_packaging(self):
        # A build's leftover in data/, which the package takes whole: the check itself runs, the build doesn't.
        check = lambda *args, **kwargs: subprocess.run(args, check=True, capture_output=True) if any("check_paths.py" in a for a in args) else None
        real = Path(build_package.__file__).resolve().parent / "package/check_paths.py"
        for name in ("", "data/rules/SNARIO.DAT", "data/mw_main.exe", "data/ui/text.json"):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                (root / "tools/package").mkdir(parents=True)
                (root / "tools/package/check_paths.py").write_bytes(real.read_bytes())
                if name:
                    (root / name).write_bytes(b"x")
                package = lambda: build_package.package(root, root / "build", root / "sdl", root / "dist", "test")
                with patch.object(build_package, "run", check), patch.object(build_package, "platform_name", return_value="linux-x86_64"), \
                        patch.object(build_package, "check_served_setup"):
                    if name:
                        with self.assertRaises(subprocess.CalledProcessError) as refused:
                            package()
                        self.assertIn(Path(name).name.encode() + b": a file of the original game", refused.exception.stdout)
                    else:
                        package()
                self.assertEqual(len(list((root / "dist").glob("*.tar.gz"))), 0 if name else 1)

    def test_missing_or_removed_library_blocks_packaging(self):
        for broken in ("missing", "libmt32emu.so.2", "_deps/libnukedopl.so"):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                if broken == "missing":
                    for lib in (root / "build").rglob("libSDL3.so*"):
                        lib.unlink()
                else:
                    (root / "build" / broken).parent.mkdir(exist_ok=True)
                    (root / "build" / broken).write_bytes(b"an old build's library")
                with patch.object(build_package, "run"), patch.object(build_package, "platform_name", return_value="linux-x86_64"), self.assertRaisesRegex(RuntimeError, "Missing runtime dependency" if broken == "missing" else "Removed libraries"):
                    build_package.package(root, root / "build", root / "sdl", root / "dist", "test")
                self.assertFalse(list((root / "dist").glob("*.tar.gz")))

    def test_windows_imports_are_in_the_package_or_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            folder, system = Path(directory) / "dist", Path(directory) / "System32"
            folder.mkdir(), system.mkdir()
            for name in ("mw1r.exe", "SDL3.dll", "msvcp140.dll", "vcruntime140.dll", "README.txt"):
                (folder / name).write_bytes(b"")
            for name in ("kernel32.dll", "vcruntime140_1.dll", "concrt140.dll"):  # a machine with the runtime installed
                (system / name).write_bytes(b"")
            imports = {"mw1r.exe": ["SDL3.dll", "KERNEL32.dll", "MSVCP140.dll", "api-ms-win-crt-heap-l1-1-0.dll"],
                       "SDL3.dll": ["VCRUNTIME140.dll"], "msvcp140.dll": ["VCRUNTIME140.dll"], "vcruntime140.dll": []}
            check = lambda: build_package.check_windows_imports(folder, lambda file: imports[file.name], system)
            check()
            for file, dll in (("mw1r.exe", "VCRUNTIME140_1.dll"), ("msvcp140.dll", "concrt140.dll"), ("SDL3.dll", "other.dll")):
                imports[file].append(dll)
                with self.assertRaisesRegex(RuntimeError, f"{file} needs {dll.lower()}"):
                    check()
                imports[file].pop()

    def test_mac_binaries_are_universal(self):
        exe, lib = Path("mw1r"), Path("libSDL3.0.dylib")
        both = {exe: ["arm64", "x86_64"], lib: ["x86_64", "arm64"]}
        build_package.check_architectures([exe, lib], both.get)
        for one in (["arm64"], ["x86_64"], []):
            with self.assertRaisesRegex(RuntimeError, r"Not universal: libSDL3.0.dylib"):
                build_package.check_architectures([exe, lib], {**both, lib: one}.get)

    def test_version_stamp(self):
        stamp = b"MW3-PROGRAM-" + b"VERSION:"
        self.assertEqual(build_package.release_tag("mw1r-v1.2.3"), "mw1r-v1.2.3")
        for label in ("v1.2.3", "mw1r-v1.2.3-test", "mw1r-v1.2", "mw1-v1.2.3", "1.2.3"):
            self.assertEqual(build_package.release_tag(label), "")
        for label, held, good in (("mw1r-v1.2.3", b"mw1r-v1.2.3", True), ("mw1r-v1.2.3", b"mw1r-v1.2.4", False), ("mw1r-v1.2.3", None, False),
                                  ("mw1r-v1.2.3-test", None, True), ("mw1r-v1.2.3-test", b"mw1r-v1.2.3", False), ("test", b"", False)):
            with tempfile.TemporaryDirectory() as directory:
                program = Path(directory) / "program"
                program.write_bytes(b"code" + (b"" if held is None else stamp + held + b"\0") + b"more")
                if good:
                    build_package.check_stamp(program, label)
                else:
                    with self.assertRaisesRegex(RuntimeError, "version stamp"):
                        build_package.check_stamp(program, label)

    def test_wrong_stamp_blocks_packaging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            with patch.object(build_package, "run"), patch.object(build_package, "check_release_tree"), patch.object(build_package, "platform_name", return_value="linux-x86_64"), self.assertRaisesRegex(RuntimeError, "version stamp"):
                build_package.package(root, root / "build", root / "sdl", root / "dist", "mw1r-v1.2.3")
            self.assertFalse(list((root / "dist").glob("*.tar.gz")))

    def test_a_release_is_packaged_only_from_its_tag(self):
        def git(tree, *args):
            subprocess.run(["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                            "-c", "tag.gpgsign=false", *args], check=True, capture_output=True)

        tag = "mw1r-v1.2.3"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "tree"
            root.mkdir()
            refused = lambda why: self.assertRaisesRegex(RuntimeError, why)
            with refused("git tree"):
                build_package.check_release_tree(root, tag)  # no git tree at all
            git(root, "init", "-q")
            (root / ".gitignore").write_text("/dist/\n")
            (root / "a.txt").write_text("one")
            git(root, "add", "-A")
            git(root, "commit", "-qm", "one")
            with refused("git tree"):
                build_package.check_release_tree(root, tag)  # no such tag
            git(root, "tag", tag)
            build_package.check_release_tree(root, tag)
            (root / "dist").mkdir()
            (root / "dist/x").write_text("ignored")
            build_package.check_release_tree(root, tag)
            with refused("not the top"):
                build_package.check_release_tree(root / "dist", tag)
            (root / "a.txt").write_text("two")
            with refused("with changes"):
                build_package.check_release_tree(root, tag)
            build_package.check_release_tree(root, tag + "-test")  # any other label takes the tree as it is
            git(root, "checkout", "-q", "a.txt")
            (root / "new.txt").write_text("untracked")
            with refused("with changes"):
                build_package.check_release_tree(root, tag)
            git(root, "add", "-A")
            with refused("with changes"):
                build_package.check_release_tree(root, tag)
            git(root, "commit", "-qm", "two")
            with refused("but the tree is at"):
                build_package.check_release_tree(root, tag)
            git(root, "tag", "-a", "mw1r-v1.2.4", "-m", "annotated")
            build_package.check_release_tree(root, "mw1r-v1.2.4")

    def test_a_release_label_is_checked_before_the_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            for platform in ("linux-x86_64", "mac", "win64"):
                with patch.object(build_package, "configure_and_build") as built, patch.object(build_package, "platform_name", return_value=platform), self.assertRaisesRegex(RuntimeError, "git tree"):
                    build_package.package(root, root / "build", root / "sdl", root / "dist", "mw1r-v1.2.3")
                built.assert_not_called()

    def test_a_notice_missing_from_the_package_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            licenses = Path(directory)
            names = [*build_package.NOTICES, *build_package.ARCHIVE_LICENCES.values(), *build_package.SOUNDFONT_LICENCES]
            for name in names:
                (licenses / name).write_text("text")
            build_package.check_notices(licenses)
            for name in names:
                (licenses / name).write_text("")
                with self.assertRaisesRegex(RuntimeError, name.replace(".", r"\.")):
                    build_package.check_notices(licenses)
                (licenses / name).unlink()
                with self.assertRaisesRegex(RuntimeError, name.replace(".", r"\.")):
                    build_package.check_notices(licenses)
                (licenses / name).write_text("text")

    def test_missing_kit_or_hidapi_licence_blocks_packaging(self):
        for licence in ("extern/re-kit/third_party/stb/LICENSE", "sdl/src/hidapi/LICENSE-bsd.txt",
                        "extern/re-kit/assets/OFL.txt", "extern/re-kit/third_party/monocypher/LICENCE.md"):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                (root / licence).unlink()
                with patch.object(build_package, "run"), patch.object(build_package, "platform_name", return_value="linux-x86_64"), self.assertRaisesRegex(RuntimeError, "Missing licence"):
                    build_package.package(root, root / "build", root / "sdl", root / "dist", "test")
                self.assertFalse(list((root / "dist").glob("*.tar.gz")))

    def test_the_files_record_is_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "package"
            (folder / "data").mkdir(parents=True)
            (folder / "mw1r").write_bytes(b"program")
            (folder / "data/a.json").write_bytes(b"data")
            root = Path(build_package.__file__).resolve().parents[1]
            build_package.write_files_record(root, folder)
            build_package.check_files_record(folder)
            (folder / "data/a.json").write_bytes(b"changed")
            with self.assertRaisesRegex(RuntimeError, "data/a.json"):
                build_package.check_files_record(folder)
            build_package.write_files_record(root, folder)
            (folder / "extra.txt").write_bytes(b"after the record")
            with self.assertRaisesRegex(RuntimeError, "extra.txt"):
                build_package.check_files_record(folder)

    def test_missing_archive_licence_or_library_blocks_packaging(self):
        for broken in ("licence", "library"):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                if broken == "licence":
                    (root / "deps/prefix/share/licenses/xz-5.8.1/COPYING.0BSD").unlink()
                else:
                    (root / "build/CMakeCache.txt").write_text("REKIT_LIBARCHIVE_LIB:FILEPATH=REKIT_LIBARCHIVE_LIB-NOTFOUND\n")
                with patch.object(build_package, "run"), patch.object(build_package, "platform_name", return_value="linux-x86_64"), self.assertRaisesRegex(RuntimeError, "Missing (licence|libarchive)"):
                    build_package.package(root, root / "build", root / "sdl", root / "dist", "test")
                self.assertFalse(list((root / "dist").glob("*.tar.gz")))

    def test_missing_or_wrong_soundfont_blocks_packaging(self):
        for broken in ("missing", "wrong", "licence"):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root)
                bank = root / "build/soundfont" / build_package.SOUNDFONT
                if broken == "missing":
                    bank.unlink()
                elif broken == "wrong":
                    bank.write_bytes(b"another bank")
                else:
                    (root / "data/music" / build_package.SOUNDFONT_LICENCES[0]).unlink()
                with patch.object(build_package, "run"), patch.object(build_package, "platform_name", return_value="linux-x86_64"), self.assertRaisesRegex(RuntimeError, "Missing soundfont|Soundfont .* hashes|Missing licence"):
                    build_package.package(root, root / "build", root / "sdl", root / "dist", "test")
                self.assertFalse(list((root / "dist").glob("*.tar.gz")))

    def test_appimage_tools_are_pinned(self):
        with tempfile.TemporaryDirectory() as directory:
            tools = Path(directory)
            for name in build_package.appimage_tools():
                (tools / name).write_bytes(name.encode())
            pins = {name: hashlib.sha256(name.encode()).hexdigest() for name in build_package.appimage_tools()}
            with patch.object(build_package, "appimage_tools", return_value=pins):
                build_package.check_appimage_tools(tools)
                (tools / "runtime-x86_64").write_bytes(b"another runtime")
                found = hashlib.sha256(b"another runtime").hexdigest()
                with self.assertRaisesRegex(RuntimeError, f"runtime-x86_64 hashes {found}, wanted {pins['runtime-x86_64']}"):
                    build_package.check_appimage_tools(tools)
                (tools / "runtime-x86_64").unlink()
                with self.assertRaisesRegex(RuntimeError, "Missing AppImage tool: .*runtime-x86_64"):
                    build_package.check_appimage_tools(tools)

    def test_program_version_from_the_label(self):
        self.assertEqual(build_package.program_version("mw1r-v1.0.0"), "1.0.0")
        self.assertEqual(build_package.program_version("1.0.0-test.436522e"), "1.0.0-test.436522e")
        self.assertEqual(build_package.program_version("mw1r-v1.0"), "mw1r-v1.0")  # not a release tag: as given

    def test_missing_data_blocks_packaging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            (root / "data/ui/hub.json").unlink()
            with patch.object(build_package, "run"), patch.object(build_package, "platform_name", return_value="linux-x86_64"), self.assertRaisesRegex(RuntimeError, "Missing game data: data/ui"):
                build_package.package(root, root / "build", root / "sdl", root / "dist", "test")
            self.assertFalse(list((root / "dist").glob("*.tar.gz")))

    def first_run_fixture(self, root, imports):
        """A stand-in program: it imports (or not), then reaches its input wait and waits."""
        for folder in ("data/rules", "data/ui"):
            (root / folder).mkdir(parents=True)
            (root / folder / "x.json").write_text("{}")
        story = 'mkdir -p "$MECHWARRIOR_SAVE_DIRECTORY/story" && echo "{}" > "$MECHWARRIOR_SAVE_DIRECTORY/story/import.json"\n'
        exe = root / "mechwarrior"
        exe.write_text("#!/bin/sh\n" + (story if imports else "")
                       + 'echo "{}" > "$MECHWARRIOR_DEBUG_CONTROL_DIRECTORY/status.json"\nexec sleep 30\n')
        exe.chmod(0o755)
        (root / "game").mkdir()
        return exe

    def test_first_run_imports_and_reaches_the_game(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exe = self.first_run_fixture(root, imports=True)
            build_package.check_first_run(exe, root / "game", timeout=20)

    def test_first_run_without_the_import_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exe = self.first_run_fixture(root, imports=False)
            with self.assertRaisesRegex(RuntimeError, "did not import the story"):
                build_package.check_first_run(exe, root / "game", timeout=2)


class VersionTests(unittest.TestCase):
    """The version a player is shown: a release's number, and any other label as it is."""
    labels = (("mw1r-v1.0.0", "1.0.0"), ("mw1r-v12.3.45", "12.3.45"), ("1.0.0-test.436522e", "1.0.0-test.436522e"), ("mw1r-v1.0.0-test", "mw1r-v1.0.0-test"))

    def test_mac_app(self):
        for label, shown in self.labels:
            plist = plistlib.loads(plistlib.dumps(build_package.mac_plist(label, "12.0")))
            self.assertEqual((plist["CFBundleShortVersionString"], plist["CFBundleVersion"], plist["LSMinimumSystemVersion"]), (shown, shown, "12.0"))
            self.assertNotIn("LSBackgroundOnly", plist)  # the shipped app is one the player sees

    def test_release_names(self):
        for label, stem, setup, old in (("mw1r-v1.2.0", "Mech1-v1.2.0", "Mech1-Setup-v1.2.0", "MW1-Rebuild-mw1r-v1.2.0-mac.dmg"),
                                        ("1.0.0-test.436522e", "Mech1-1.0.0-test.436522e", "Mech1-Setup-1.0.0-test.436522e",
                                         "MW1-Rebuild-1.0.0-test.436522e-mac.dmg")):
            self.assertEqual((build_package.file_stem(label), build_package.setup_stem(label), build_package.old_name(label, "mac.dmg")),
                             (stem, setup, old))

    def test_the_program_asks_its_update_for_the_names_packaging_makes(self):
        # src/SDL/SDLSetup.cpp's release_file, each kind's pattern with {version} as the release's X.Y.Z.
        source = (Path(build_package.__file__).resolve().parent.parent / "src/SDL/SDLSetup.cpp").read_text(encoding="utf-8")
        body = source[source.index("std::string release_file(rekit::InstallKind kind)"):]
        body = body[:body.index("\n}\n")]
        asked = {p.replace("{version}", "1.2.0") for p in re.findall(r'return "([^"]+)";', body)}
        stem = build_package.file_stem("mw1r-v1.2.0")
        made = {build_package.setup_stem("mw1r-v1.2.0") + ".exe", f"{stem}-mac.dmg", f"{stem}-x86_64.AppImage",
                f"{stem}-win64.zip", f"{stem}-linux-x86_64.tar.gz"}
        self.assertEqual(asked - {""}, made)

    def test_windows_setup(self):
        for label, shown in self.labels:
            with tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
                setup = output / (build_package.setup_stem(label) + ".exe")
                with patch.object(build_package, "find_iscc", return_value="iscc"), \
                        patch.object(build_package.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "Inno Setup", "")), \
                        patch.object(build_package, "run", side_effect=lambda *args: setup.write_bytes(b"setup")) as iscc:
                    build_package.windows_installer(output, output / "stage", output, label, output)
                given = iscc.call_args[0]
                self.assertIn(f"/DAppVersion={shown}", given)
                self.assertIn(f"/DStem={build_package.setup_stem(label)}", given)
                self.assertTrue(Path(str(setup) + ".sha256").is_file())


class SetupAppIdTests(unittest.TestCase):
    """A test build's stand-in AppId: in the program's build and the Setup's, never in a release's."""
    stand_in = "0F1E2D3C-4B5A-4978-8695-A4B3C2D1E0F9"

    def test_the_setup_has_one_appid_and_the_program_reads_it_from_the_build(self):
        root = Path(build_package.__file__).resolve().parent.parent
        script = (root / "tools/package/installer.iss").read_text(encoding="utf-8")
        found = re.findall(r'^#define ReleaseGuid "([0-9A-F-]+)"$', script, re.MULTILINE)
        self.assertEqual(len(found), 1)
        self.assertEqual(script.count(found[0]), 1)  # nowhere else in the Setup
        source = (root / "src/SDL/SDLSetup.cpp").read_text(encoding="utf-8")
        self.assertNotIn(found[0], source)
        self.assertIn('{" MECHWARRIOR_SETUP_APPID "}_is1', source)

    def test_a_stand_in_goes_to_cmake_and_iscc_and_none_resets_the_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(build_package, "run") as ran:
                build_package.configure_and_build(root, root / "build", root / "sdl", "1.0.0-test", self.stand_in)
                build_package.configure_and_build(root, root / "build", root / "sdl", "1.0.0-test")
            self.assertIn(f"-DMECHWARRIOR_SETUP_APPID={self.stand_in}", ran.call_args_list[0][0])
            self.assertIn("-UMECHWARRIOR_SETUP_APPID", ran.call_args_list[2][0])
            setup = root / (build_package.setup_stem("1.0.0-test") + ".exe")
            with patch.object(build_package, "find_iscc", return_value="iscc"), \
                    patch.object(build_package.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "Inno Setup", "")), \
                    patch.object(build_package, "run", side_effect=lambda *args: setup.write_bytes(b"setup")) as iscc:
                build_package.windows_installer(root, root / "stage", root, "1.0.0-test", root, self.stand_in)
                given = iscc.call_args[0]
                self.assertIn(f"/DAppGuid={self.stand_in}", given)
                self.assertIn("/DAppTitle=MechWarrior 1 Rebuild stand-in 0F1E2D3C", given)
                self.assertIn("/DRootRecordName=battletech-root-stand-in-0F1E2D3C.txt", given)
                build_package.windows_installer(root, root / "stage", root, "1.0.0-test", root)
                self.assertFalse(any(str(a).startswith(("/DAppGuid=", "/DAppTitle=", "/DRootRecordName="))
                                     for a in iscc.call_args[0]))

    def test_a_release_or_a_bad_guid_is_refused_before_the_build(self):
        for label, appid in (("mw1r-v1.2.3", self.stand_in), ("1.0.0-test", "{" + self.stand_in + "}"),
                             ("1.0.0-test", self.stand_in.lower())):
            with patch.object(build_package, "configure_and_build") as built, self.assertRaises(ValueError):
                build_package.package(Path("/nonexistent"), Path("/nonexistent/build"), Path("/nonexistent/sdl"),
                                      Path("/nonexistent/dist"), label, appid=appid)
            built.assert_not_called()
        build_package.check_setup_appid("1.0.0-test", self.stand_in)
        build_package.check_setup_appid("mw1r-v1.2.3", None)


class BackgroundAppTests(unittest.TestCase):
    """A check's runs of a Mac app are its background copy's."""

    def test_a_program_outside_an_app_runs_itself(self):
        with tempfile.TemporaryDirectory() as directory:
            for program in (Path(directory) / "mw1r", Path(directory) / "Contents/MacOS/mw1r"):  # the second: no Info.plist
                program.parent.mkdir(parents=True, exist_ok=True)
                program.write_bytes(b"")
                with background_app.runnable(program) as runs:
                    self.assertEqual(runs, program)

    def app(self, folder, program=b"#!/bin/sh\nexit 0\n"):
        app = Path(folder) / "A game.app"
        for name in ("MacOS/mw1r", "Resources/data/rules/x.json"):
            (app / "Contents" / name).parent.mkdir(parents=True, exist_ok=True)
            (app / "Contents" / name).write_bytes(program if name == "MacOS/mw1r" else b"{}")
        (app / "Contents/MacOS/mw1r").chmod(0o755)
        (app / "Contents/Info.plist").write_bytes(plistlib.dumps(build_package.mac_plist("mw1r-v1.2.3", "12.0")))
        subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True, capture_output=True)
        return app

    def files(self, app):
        return {str(f.relative_to(app)): f.read_bytes() for f in Path(app).rglob("*") if f.is_file()}

    @unittest.skipIf(sys.platform != "darwin", "A Mac's apps and signatures")
    def test_the_smoke_runs_the_copy_and_leaves_the_app(self):
        with tempfile.TemporaryDirectory() as directory:
            app = self.app(directory)
            before, ran = self.files(app), []

            def seen(program, *args):
                copy = program.parents[2]
                ran.append(copy)
                self.assertEqual(program.name, "mw1r")
                self.assertFalse(os.path.samefile(copy, app))
                subprocess.run(["codesign", "--verify", "--deep", "--strict", str(copy)], check=True)
                now = self.files(copy)
                self.assertEqual(plistlib.loads(now["Contents/Info.plist"]), {**plistlib.loads(before["Contents/Info.plist"]), "LSBackgroundOnly": True})
                self.assertEqual({k: v for k, v in now.items() if k in before and before[k] != v}.keys() - {"Contents/Info.plist"},
                                 {k for k in before if "_CodeSignature" in k and before[k] != now.get(k)})
                self.assertEqual(now.keys(), before.keys())

            with patch.multiple(build_package, check_usage=DEFAULT, check_served_setup=DEFAULT, check_first_run=DEFAULT,
                                check_found_first_run=DEFAULT) as checks:
                for check in checks.values():
                    check.side_effect = seen
                build_package.smoke(app / "Contents/MacOS/mw1r", Path(directory))
                for check in checks.values():
                    check.assert_called_once()
            self.assertEqual(len(set(ran)), 1)
            self.assertFalse(ran[0].exists())
            self.assertEqual(self.files(app), before)

    @unittest.skipIf(sys.platform != "darwin", "ditto")
    def test_the_images_hold_the_games_folder_and_the_old_name_one_the_app_at_its_top(self):
        def entries(stage):  # what an image's top shows, not what is inside the app
            return sorted(str(p.relative_to(stage)) + ("@" if p.is_symlink() else "") for p in stage.rglob("*")
                          if not any(part.endswith(".app") for part in p.relative_to(stage).parts[:-1]))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = self.app(directory)
            readme = root / "README.txt"
            readme.write_text("read me")
            staged = build_package.stage_dmg(root / "dmg", app, readme, build_package.APP_NAME)
            folder = build_package.APP_NAME
            self.assertEqual(entries(root / "dmg"), sorted(["Applications@", folder, f"{folder}/{app.name}", "Read me.txt"]))
            self.assertEqual(staged, root / "dmg" / folder / app.name)
            self.assertEqual(os.readlink(root / "dmg/Applications"), "/Applications")
            flat = build_package.stage_dmg(root / "dmg-flat", app, readme, None)
            self.assertEqual(entries(root / "dmg-flat"), sorted(["Applications@", app.name, "Read me.txt"]))
            self.assertEqual(flat, root / "dmg-flat" / app.name)
            self.assertEqual(self.files(staged), self.files(app))
            self.assertEqual(self.files(flat), self.files(app))

    @unittest.skipIf(sys.platform != "darwin", "A Mac's apps and signatures")
    def test_the_copy_of_a_runtime_signed_app_has_no_runtime(self):
        def flags(app):
            shown = subprocess.run(["codesign", "-dv", str(app)], capture_output=True, text=True).stderr
            return re.search(r"flags=\S+", shown).group()

        with tempfile.TemporaryDirectory() as directory:
            app = self.app(directory)
            subprocess.run(["codesign", "--force", "--sign", "-", "--options", "runtime", str(app)], check=True,
                           capture_output=True)
            self.assertIn("runtime", flags(app))
            out = Path(directory) / "out"
            out.mkdir()
            copy = background_app.background_copy(app, out)
            self.assertNotIn("runtime", flags(copy))
            self.assertIn("runtime", flags(app))
            subprocess.run(["codesign", "--verify", "--deep", "--strict", str(copy)], check=True)

    @unittest.skipIf(sys.platform != "darwin", "A Mac's apps and signatures")
    def test_the_smoke_starts_an_unlaunched_copy_of_the_apps_own_program_once_with_status(self):
        # The built app is never started: once notarized, a launched bundle can't be stapled (Error 73).
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "started.txt"
            app = self.app(directory, f'#!/bin/sh\necho "$0 $*" >> "{log}"\nexit 0\n'.encode())
            with patch.multiple(build_package, check_usage=DEFAULT, check_served_setup=DEFAULT, check_first_run=DEFAULT,
                                check_found_first_run=DEFAULT):
                build_package.smoke(app / "Contents/MacOS/mw1r", Path(directory))
            started = log.read_text().splitlines()
            self.assertEqual(len(started), 1)
            program, _, args = started[0].rpartition(" ")
            self.assertEqual(args, "--status")
            self.assertTrue(program.endswith(f"/{app.name}/Contents/MacOS/mw1r"))
            self.assertNotEqual(Path(program).parents[2], app)
            self.assertIn("mw1-own-signature-", program)

    @unittest.skipIf(sys.platform != "darwin", "A Mac's apps and signatures")
    def test_an_app_with_a_broken_signature_is_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            app = self.app(directory)
            (app / "Contents/Resources/data/rules/x.json").write_text("changed")
            with patch.multiple(build_package, check_usage=DEFAULT, check_served_setup=DEFAULT, check_first_run=DEFAULT,
                                check_found_first_run=DEFAULT) as checks:
                with self.assertRaisesRegex(RuntimeError, "codesign"):
                    build_package.smoke(app / "Contents/MacOS/mw1r", Path(directory))
                for check in checks.values():
                    check.assert_not_called()

    def test_an_architecture_is_for_an_app(self):
        with self.assertRaisesRegex(RuntimeError, "a Mac app only"):
            with background_app.runnable(Path("mw1r"), "x86_64"):
                self.fail("ran")

    @unittest.skipIf(sys.platform != "darwin", "A Mac's apps and signatures")
    def test_one_half_of_the_program(self):
        with tempfile.TemporaryDirectory() as directory:
            app = self.app(directory, program=Path("/usr/bin/true").read_bytes())  # a universal one; only looked at
            before = self.files(app)
            archs = lambda file: subprocess.run(["lipo", "-archs", str(file)], check=True, capture_output=True, text=True).stdout.split()
            self.assertGreater(len(archs(app / "Contents/MacOS/mw1r")), 1)
            with background_app.runnable(app / "Contents/MacOS/mw1r", "x86_64") as program:
                self.assertEqual(archs(program), ["x86_64"])
                subprocess.run(["codesign", "--verify", "--deep", "--strict", str(program.parents[2])], check=True)
            with self.assertRaisesRegex(RuntimeError, "lipo"):
                with background_app.runnable(app / "Contents/MacOS/mw1r", "ppc"):
                    self.fail("ran")
            self.assertEqual(self.files(app), before)

    @unittest.skipIf(sys.platform != "darwin", "A Mac's apps and signatures")
    def test_by_hand(self):
        with tempfile.TemporaryDirectory() as directory:
            app, out = self.app(directory), Path(directory) / "out"
            out.mkdir()
            tool = [sys.executable, "-I", background_app.__file__, str(app), str(out)]
            found = subprocess.run(tool, capture_output=True, text=True)
            self.assertEqual(found.returncode, 0, found.stderr)
            self.assertTrue(os.path.samefile(found.stdout.strip(), out / app.name / "Contents/MacOS/mw1r"))
            self.assertNotEqual(subprocess.run(tool, capture_output=True).returncode, 0)  # a copy is there already
            self.assertTrue(plistlib.loads((out / app.name / "Contents/Info.plist").read_bytes())["LSBackgroundOnly"])


class FolderToolTests(unittest.TestCase):
    """check_paths.py and sums.py, run on a folder of their own."""
    tools = Path(build_package.__file__).resolve().parent / "package"

    def tool(self, name, folder, *flags):
        return subprocess.run([sys.executable, "-I", str(self.tools / name), *flags, str(folder)], capture_output=True, text=True)

    def test_old_names_copies_every_file_but_the_image_and_checks_them_after_the_sums(self):
        new = ["Mech1-v1.2.0-win64.zip", "Mech1-Setup-v1.2.0.exe", "Mech1-v1.2.0-x86_64.AppImage",
               "Mech1-v1.2.0-linux-x86_64.tar.gz", "Mech1-v1.2.0-mac.dmg"]
        old = ["MW1-Rebuild-mw1r-v1.2.0-win64.zip", "MW1-Rebuild-mw1r-v1.2.0-Setup.exe", "MW1-Rebuild-mw1r-v1.2.0-x86_64.AppImage",
               "MW1-Rebuild-mw1r-v1.2.0-linux-x86_64.tar.gz"]
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for n in new:
                (folder / n).write_bytes(n.encode())
            # The old-name image is build_package.py's own: without it, no copies are made.
            self.assertNotEqual(self.tool("old_names.py", folder).returncode, 0)
            (folder / "MW1-Rebuild-mw1r-v1.2.0-mac.dmg").write_bytes(b"the flat image")
            made = self.tool("old_names.py", folder)
            self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
            for n, o in zip(new, old):
                self.assertEqual((folder / o).read_bytes(), (folder / n).read_bytes())
            self.assertEqual((folder / "MW1-Rebuild-mw1r-v1.2.0-mac.dmg").read_bytes(), b"the flat image")
            self.assertEqual(self.tool("old_names.py", folder, "--check").returncode, 1)  # no SHA256SUMS yet
            sums = self.tool("sums.py", folder)
            self.assertEqual(sums.returncode, 0, sums.stderr)
            checked = self.tool("old_names.py", folder, "--check")
            self.assertEqual(checked.returncode, 0, checked.stdout)
            # Broken: a copy that differs, then one that is gone.
            (folder / old[0]).write_bytes(b"other")
            self.assertIn("differs", self.tool("old_names.py", folder, "--check").stdout)
            (folder / old[0]).unlink()
            self.assertIn(f"{old[0]} is missing", self.tool("old_names.py", folder, "--check").stdout)

    def test_check_paths_allows_the_name_only_in_a_public_github_address(self):
        name = "someonemadeup"
        for text, code in [("https://github.com/someonemadeup/x/releases", 0),
                           ("https://api.github.com/repos/someonemadeup/x", 0),
                           ("https://raw.githubusercontent.com/someonemadeup/x/main/catalog.json", 0),
                           ("https://raw.githubusercontent.com/someosomeonemadeup/x", 0),
                           ("https://example.com/someonemadeup/x", 1),
                           ("built by someonemadeup", 1)]:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "mw1r.exe").write_text(text)
                found = subprocess.run([sys.executable, "-I", str(self.tools / "check_paths.py"), d, name],
                                       capture_output=True, text=True)
                self.assertEqual(found.returncode, code, text)

    def test_check_paths_refuses_every_game_file_by_name(self):
        table = (self.tools.parent.parent / "src/Setup/GameFilesTable.cpp").read_text(encoding="utf-8")
        played = sorted(set(re.findall(r'^\s*\{"([A-Z0-9_]+\.[A-Z]+)"', table, re.MULTILINE)))
        self.assertGreater(len(played), 100)
        others = ["MW.EXE", "MW_MAIN.EXE", "MW_TANDY.EXE", "MW_CPICS.EXE", "BTECH.EXE", "BIG.GAM", "DATA.DEF",
                  "import.json", "text.json", "words.json", "event_text.json", "missions.json", "native.json", "pilots.json", "planets.json"]
        ours = ["mw1r", "mw1r.exe", "SDL3.dll", "libSDL3.so.0", "events.json", "units.json", "FluidR3_GM-subset.sf2", "MechWarrior.ini", "setup-kit-settings.json",
                "badge.png", "mechwarrior.icns", "README.txt", "soundfont_subset.sha256", "CodeResources"]
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "package" / "data" / "deeper"
            folder.mkdir(parents=True)
            for name in ours:
                (folder / name).write_bytes(b"ours")
            found = self.tool("check_paths.py", folder.parent.parent)
            self.assertEqual(found.returncode, 0, found.stdout + found.stderr)
            for names in (played + others, [n.lower() for n in played + others]):
                for name in names:
                    (folder / name).write_bytes(b"")
                found = self.tool("check_paths.py", folder.parent.parent)
                self.assertEqual(found.returncode, 1)
                refused = re.findall(r"([^/\\]+): a file of the original game", found.stdout)
                self.assertEqual(sorted(refused), sorted(names))
                for name in names:
                    (folder / name).unlink()
            try:
                (folder / "BTECH.EXE").symlink_to("units.json")
            except OSError:
                return  # Windows without the right to make links
            self.assertEqual(self.tool("check_paths.py", folder.parent.parent).returncode, 1)  # a link by that name too

    def test_the_digest_ends_its_line_with_a_newline_alone(self):
        # Text is written as on Windows here, so a digest written as text is caught on every system.
        real = Path.write_text
        windows = lambda path, data, encoding=None, errors=None, newline=None: real(path, data, encoding, errors, newline or "\r\n")
        with tempfile.TemporaryDirectory() as directory, patch.object(Path, "write_text", windows):
            file = Path(directory) / "MW1-Rebuild-test-Setup.exe"
            file.write_bytes(b"setup")
            build_package.write_digest(file)
            written = (Path(directory) / (file.name + ".sha256")).read_bytes()
            self.assertNotIn(b"\r", written)
            self.assertEqual(written, hashlib.sha256(b"setup").hexdigest().encode() + b"  " + file.name.encode() + b"\n")

    def test_sums_leaves_out_itself_and_the_single_sums(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("b.zip", "a.dmg"):
                (folder / name).write_bytes(name.encode())
                (folder / (name + ".sha256")).write_text("x")
            for _ in range(2):  # a second run finds the SHA256SUMS of the first
                found = self.tool("sums.py", folder)
                self.assertEqual(found.returncode, 0, found.stdout + found.stderr)
                self.assertEqual((folder / "SHA256SUMS").read_bytes(), b"".join(
                    hashlib.sha256(n.encode()).hexdigest().encode() + b"  " + n.encode() + b"\n" for n in ("a.dmg", "b.zip")))
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "only.sha256").write_text("x")
            found = self.tool("sums.py", directory)
            self.assertNotEqual(found.returncode, 0)
            self.assertFalse((Path(directory) / "SHA256SUMS").exists())



class RpathTests(unittest.TestCase):
    def test_a_build_folder_with_a_space_is_kept_whole(self):
        lines = ["Load command 20", "          cmd LC_RPATH", "      cmdsize 64",
                 "         path /Volumes/Disk/Projects/a game/build-package/sdl3 (offset 12)",
                 "Load command 21", "          cmd LC_RPATH", "      cmdsize 32", "         path @loader_path (offset 12)",
                 "Load command 40", "          cmd LC_RPATH", "      cmdsize 64",
                 "         path /Volumes/Disk/Projects/a game/build-package/sdl3 (offset 12)"]
        self.assertEqual(build_package.build_rpaths(lines),
                         ["/Volumes/Disk/Projects/a game/build-package/sdl3", "@loader_path"])


class MacSigningTests(unittest.TestCase):
    """The commands only: run is a mock, so nothing is signed, and the identity is a made-up word."""

    def calls(self, work, env):
        root = Path(work)
        app, dmg = root / "MechWarrior 1 Rebuild.app", root / "x.dmg"
        frameworks = app / "Contents/Frameworks"
        frameworks.mkdir(parents=True)
        (frameworks / "libSDL3.0.dylib").write_text("fixture")
        with patch.dict(os.environ, env, clear=False), patch.object(build_package, "run") as run:
            for name in ("RE_SIGN_IDENTITY", "MW3_SIGN_IDENTITY"):
                if name not in env:
                    os.environ.pop(name, None)
            build_package.sign_app(root, app, frameworks, app / "Contents/MacOS/mechwarrior", "mw.entitlements")
            build_package.notarize_dmg(root, dmg, app)
        return root, app, dmg, [c.args for c in run.call_args_list]

    def test_without_an_identity_it_is_signed_ad_hoc_and_the_dmg_is_left(self):
        with tempfile.TemporaryDirectory() as d:
            root, app, dmg, calls = self.calls(d, {})
            self.assertTrue(all(c[0] == "codesign" for c in calls))
            self.assertEqual(sum(1 for c in calls if c[:4] == ("codesign", "--force", "--sign", "-")), 3)
            self.assertEqual(calls[-1], ("codesign", "--verify", "--deep", "--strict", str(app)))

    def test_with_an_identity_the_kit_alone_signs_and_notarizes(self):
        with tempfile.TemporaryDirectory() as d:
            root, app, dmg, calls = self.calls(d, {"RE_SIGN_IDENTITY": "made-up"})
            signer = str(root / build_package.SIGNER)
            self.assertEqual(calls, [(signer, "app", str(app), "--entitlements", "mw.entitlements"),
                                     ("codesign", "--verify", "--deep", "--strict", str(app)),
                                     (signer, "dmg", str(dmg), str(app))])
            self.assertFalse(any("made-up" in a for c in calls for a in c))

    def test_the_kits_older_name_counts_as_an_identity(self):
        with patch.dict(os.environ, {"MW3_SIGN_IDENTITY": "made-up"}, clear=False):
            os.environ.pop("RE_SIGN_IDENTITY", None)
            self.assertTrue(build_package.developer_id())

    def test_the_signer_is_the_kits(self):
        self.assertTrue((Path(__file__).resolve().parent.parent / build_package.SIGNER).is_file())



def tiny_pe(resources, extra=b""):
    """A minimal PE32+ file: one .rsrc section holding `resources` ({type: bytes}, one name, one language each) and
    `extra` after them (bytes that are not a resource)."""
    import struct
    rsrc = bytearray()
    kinds = sorted(resources)
    # Root directory, then one name directory and one language directory per type, then the data entries and data.
    root = 0
    name_dirs = 16 + 8 * len(kinds)
    lang_dirs = name_dirs + 24 * len(kinds)
    data_entries = lang_dirs + 24 * len(kinds)
    data_start = data_entries + 16 * len(kinds)
    blobs, at = [], data_start
    for k in kinds:
        blobs.append((at, resources[k]))
        at += (len(resources[k]) + 7) & ~7
    rsrc += struct.pack("<IIHHHH", 0, 0, 0, 0, 0, len(kinds))
    for i, k in enumerate(kinds):
        rsrc += struct.pack("<II", k, 0x80000000 | (name_dirs + 24 * i))
    for i in range(len(kinds)):
        rsrc += struct.pack("<IIHHHH", 0, 0, 0, 0, 0, 1) + struct.pack("<II", 1, 0x80000000 | (lang_dirs + 24 * i))
    for i in range(len(kinds)):
        rsrc += struct.pack("<IIHHHH", 0, 0, 0, 0, 0, 1) + struct.pack("<II", 1033, data_entries + 16 * i)
    for offset, blob in blobs:
        rsrc += struct.pack("<IIII", 0x1000 + offset, len(blob), 0, 0)
    for offset, blob in blobs:
        rsrc += blob + b"\0" * (((len(blob) + 7) & ~7) - len(blob))
    rsrc += extra
    dos = b"MZ" + b"\0" * 0x3A + struct.pack("<I", 0x40)
    coff = struct.pack("<HHIIIHH", 0x8664, 1, 0, 0, 0, 240, 0x22)
    optional = bytearray(240)
    struct.pack_into("<H", optional, 0, 0x20B)
    if resources:
        struct.pack_into("<II", optional, 112 + 2 * 8, 0x1000, len(rsrc))
    section = b".rsrc\0\0\0" + struct.pack("<IIIIIIHHI", len(rsrc), 0x1000, len(rsrc), 0x200, 0, 0, 0, 0, 0x40000040)
    head = dos + b"PE\0\0" + coff + bytes(optional) + section
    return head + b"\0" * (0x200 - len(head)) + bytes(rsrc)


UTF8_MANIFEST = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<assembly manifestVersion="1.0">'
                 b'<application><windowsSettings><activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/'
                 b'WindowsSettings">UTF-8</activeCodePage></windowsSettings></application></assembly>')
PLAIN_MANIFEST = b'<assembly manifestVersion="1.0"><trustInfo/></assembly>'


class CodePageTests(unittest.TestCase):
    """The UTF-8 code page in every program of a Windows package (check_utf8_code_pages, 2026-11-29)."""

    def test_only_a_manifest_resource_naming_utf8_counts(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "SDL3.dll").write_bytes(tiny_pe({24: PLAIN_MANIFEST}))  # not a program: not read
            (folder / "game.exe").write_bytes(tiny_pe({24: UTF8_MANIFEST, 16: b"version"}))
            build_package.check_utf8_code_pages(folder)
            refused = {
                "a manifest without it": tiny_pe({24: PLAIN_MANIFEST}),
                "no resources": tiny_pe({}),
                "the words outside any resource": tiny_pe({24: PLAIN_MANIFEST}, extra=UTF8_MANIFEST),
                "the words in another resource": tiny_pe({24: PLAIN_MANIFEST, 16: UTF8_MANIFEST}),
                "another code page": tiny_pe({24: UTF8_MANIFEST.replace(b">UTF-8<", b">Legacy<")}),
            }
            for case, program in refused.items():
                with self.subTest(case):
                    (folder / "tool.exe").write_bytes(program)
                    with self.assertRaisesRegex(RuntimeError, r"No UTF-8 code page in the manifest of tool\.exe$|"
                                                r"No UTF-8 code page in the manifest of tool\.exe \("):
                        build_package.check_utf8_code_pages(folder)
            (folder / "tool.exe").write_bytes(b"not a program")
            with self.assertRaisesRegex(RuntimeError, "Not a Windows program"):
                build_package.check_utf8_code_pages(folder)
            (folder / "tool.exe").unlink()
            (folder / "game.exe").unlink()
            with self.assertRaisesRegex(RuntimeError, "No program in"):
                build_package.check_utf8_code_pages(folder)


class KnownFilesTests(unittest.TestCase):
    """The 1.0.0-1.0.2 Setups' known-files table (tools/package/known_files.py, 2026-11-29)."""

    @staticmethod
    def tool():
        sys.path.insert(0, str(Path(__file__).resolve().parent / "package"))
        try:
            import known_files
        finally:
            sys.path.pop(0)
        return known_files

    def test_every_sum_a_name_shipped_with_from_the_zips(self):
        import zipfile
        known_files = self.tool()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for version, program in (("1.0.0", b"one"), ("1.0.1", b"two")):
                with zipfile.ZipFile(d / f"MW1-Rebuild-mw1r-v{version}-win64.zip", "w") as z:
                    z.writestr(f"MW1-Rebuild-mw1r-v{version}-win64/mw1r.exe", program)
                    z.writestr(f"MW1-Rebuild-mw1r-v{version}-win64/data/ui/hub.json", b"hub")
                    z.writestr(f"MW1-Rebuild-mw1r-v{version}-win64/data/", b"")
            zips = sorted(d.glob("*.zip"))
            out = d / "known-files.txt"
            self.assertEqual(known_files.main([str(out)] + [str(z) for z in zips]), 0)
            lines = [l for l in out.read_text(encoding="utf-8").splitlines() if not l.startswith("#")]
            sha = lambda b: hashlib.sha256(b).hexdigest()
            self.assertEqual(lines, [f"{sha(b'hub')}  data/ui/hub.json"] + sorted(
                [f"{sha(b'one')}  mw1r.exe", f"{sha(b'two')}  mw1r.exe"], key=lambda l: (l[66:], l[:64])))
            self.assertEqual(known_files.main(["--check", str(out)] + [str(z) for z in zips]), 0)
            out.write_text(out.read_text(encoding="utf-8") + "0" * 64 + "  extra\n", encoding="utf-8")
            self.assertEqual(known_files.main(["--check", str(out)] + [str(z) for z in zips]), 1)
            for bad in ("Two-tops/x", "../x"):
                with zipfile.ZipFile(d / "bad.zip", "w") as z:
                    z.writestr("Top/mw1r.exe", b"x")
                    z.writestr(bad if bad.startswith("Two") else "Top/" + bad, b"x")
                with self.assertRaises(ValueError):
                    known_files.table([d / "bad.zip"])

    def test_the_committed_table(self):
        text = (Path(__file__).resolve().parent / "package/known-files.txt").read_text(encoding="utf-8")
        heads = re.findall(r"^# (MW1-Rebuild-mw1r-v[0-9.]+-win64\.zip) [0-9a-f]{64}$", text, re.M)
        self.assertEqual(heads, [f"MW1-Rebuild-mw1r-v1.0.{n}-win64.zip" for n in range(3)])
        pairs = [l for l in text.splitlines() if l and not l.startswith("#")]
        self.assertTrue(pairs and all(re.fullmatch(r"[0-9a-f]{64}  [A-Za-z0-9._/-]+", l) for l in pairs))
        self.assertEqual(len(pairs), len(set(pairs)))
        self.assertFalse([l for l in pairs if ".." in l[66:] or l[66:].startswith(("/", "install/"))])
        self.assertIn("mw1r.exe", {l[66:] for l in pairs})


class StoppedSetupTests(unittest.TestCase):
    """A Setup stopped part way leaves the old game (docs/RELEASING.md): the program is written last, and nothing is
    removed before it."""

    def test_the_program_is_the_last_file_and_nothing_goes_before_it(self):
        iss = (Path(build_package.__file__).resolve().parent / "package/installer.iss").read_text(encoding="utf-8")
        files = re.findall(r'^Source: .*DestDir: "\{app\}".*$', iss, re.M)
        self.assertIn(r'Excludes: "\mw1r.exe"', files[0])
        self.assertTrue(files[-1].startswith(r'Source: "{#Dist}\mw1r.exe"'), files[-1])
        self.assertNotRegex(iss, r"(?m)^\[InstallDelete\]")

    def test_an_uninstall_deletes_no_folder_whole(self):
        # Inno's default list mode would keep the earlier versions' entry that deletes data (BT-219).
        iss = (Path(build_package.__file__).resolve().parent / "package/installer.iss").read_text(encoding="utf-8")
        self.assertNotIn("Type: filesandordirs", iss)
        self.assertIn("\nUninstallLogMode=overwrite\n", iss)


if __name__ == "__main__":
    unittest.main()
