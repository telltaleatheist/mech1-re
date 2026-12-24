// MechWarrior 1's setup recipe (src/Setup/Setup.h) over re-kit. The game-free parts always run: the
// player's folder's name, the family folder's order (in use, moved from MicroProse, a failed move, the
// previews' copied), the carry-over (never overwriting, once only), MechWarrior.ini's game_folder, the
// verdicts on folders that are not the game, an install refusing a folder that is not ours, --status's answer
// writing nothing. With the player's files (MW1O_GAME, MW1O_BTECH_REFERENCE, MW1O_BTECH_1990) the game parts run
// too: each revision judged, an install from a folder and from a zip (built here, in the work folder, never kept),
// an entry climbing out of the archive left out. Prints names and counts only, never the game's bytes.
//
//     setup_test <work folder>
#include "own_home.h"
#include <rekit/disc_images.h>
#include <rekit/family.h>
#if !defined(_WIN32)
#include <sys/stat.h>
#endif
#include "Setup/FileCheck.h"
#include "Setup/ProgramRecord.h"
#include "Setup/Setup.h"
#include "Support/Sha256.h"

#include <rekit/archive.h>
#include <rekit/files.h>
#include <rekit/manifest.h>
#include <rekit/player_files.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#if REKIT_HAVE_LIBARCHIVE
#include <archive.h>
#include <archive_entry.h>
#endif

namespace fs = std::filesystem;
namespace setup = mw1o::setup;

namespace {

int g_failures = 0;
void check(bool ok, const std::string& what) {
  std::printf("%s %s\n", ok ? "ok  " : "FAIL", what.c_str());
  if (!ok) ++g_failures;
}

void write(const fs::path& p, const std::string& text) {
  fs::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary) << text;
}
std::string read(const fs::path& p) {
  std::ifstream in(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}
size_t count_files(const fs::path& d) {
  std::error_code ec;
  size_t n = 0;
  for (auto it = fs::recursive_directory_iterator(d, ec); !ec && it != fs::recursive_directory_iterator(); it.increment(ec)) ++n;
  return n;
}

#if REKIT_HAVE_LIBARCHIVE
// A zip of `files` (name in the archive, path on disk; an empty path writes a short text entry).
bool make_zip(const fs::path& out, const std::vector<std::pair<std::string, fs::path>>& files) {
  archive* a = archive_write_new();
  archive_write_set_format_zip(a);
  if (archive_write_open_filename(a, out.string().c_str()) != ARCHIVE_OK) return archive_write_free(a), false;
  for (const auto& [name, path] : files) {
    const std::string data = path.empty() ? std::string("not the game\n") : read(path);
    archive_entry* e = archive_entry_new();
    archive_entry_set_pathname(e, name.c_str());
    archive_entry_set_size(e, static_cast<la_int64_t>(data.size()));
    archive_entry_set_filetype(e, AE_IFREG);
    archive_entry_set_perm(e, 0644);
    archive_write_header(a, e);
    archive_write_data(a, data.data(), data.size());
    archive_entry_free(e);
  }
  archive_write_close(a);
  archive_write_free(a);
  return true;
}
#endif

// The family folder's order on each start (setup::settle_user_folder), each branch on folders of its own.
void family_folder(const fs::path& base) {
  std::error_code ec;
  const fs::path bt = base / "BattleTech" / setup::kApplication, mp = base / "MicroProse" / setup::kApplication;
  const fs::path preview = base / setup::kOldOrganisation / setup::kOldApplication;
  const std::string folder = (bt / "").string(), old = (mp / "").string();  // ending in a separator, as SDL names them
  const auto fresh = [&] { fs::remove_all(base, ec); fs::create_directories(base); };

  // 1. The BattleTech folder in use: used as it is, a MicroProse one beside it left alone.
  fresh();
  write(bt / "saves" / "A.SAV", "battletech");
  write(mp / "saves" / "A.SAV", "microprose");
  setup::Settled s = setup::settle_user_folder(folder, preview.string());
  check(s.kind == setup::Settled::kInUse && s.folder == folder && read(bt / "saves" / "A.SAV") == "battletech" &&
            read(mp / "saves" / "A.SAV") == "microprose" && setup::unmoved_folder(folder).empty(),
        "family: a BattleTech folder in use is used, never merged with MicroProse's");

  // 2. Only MicroProse's: renamed across once (an empty BattleTech one, as SDL makes it, replaced), MicroProse gone.
  fresh();
  write(mp / "saves" / "A.SAV", "microprose");
  write(mp / "MechWarrior.ini", "game_folder=/x\n");
  write(preview / "saves" / "B.SAV", "preview");
  fs::create_directories(bt);
  check(setup::unmoved_folder(folder) == old, "family: before the move, the MicroProse folder is the one in use");
  s = setup::settle_user_folder(folder, preview.string());
  check(s.kind == setup::Settled::kMoved && s.folder == folder && s.from == old, "family: MicroProse's folder moved");
  check(read(bt / "saves" / "A.SAV") == "microprose" && fs::exists(bt / "MechWarrior.ini") && count_files(bt) == 3,
        "family: everything moved, nothing of the previews' copied in");
  check(!fs::exists(mp) && !fs::exists(base / "MicroProse"), "family: the emptied MicroProse folder removed");
  check(setup::unmoved_folder(folder).empty() &&
            setup::settle_user_folder(folder, preview.string()).kind == setup::Settled::kInUse,
        "family: the next start uses the moved folder");

  // 2, with another game in MicroProse: moved, MicroProse kept.
  fresh();
  write(mp / "saves" / "A.SAV", "microprose");
  write(base / "MicroProse" / "Another Game" / "x.cfg", "another game's");
  s = setup::settle_user_folder(folder, preview.string());
  check(s.kind == setup::Settled::kMoved && read(base / "MicroProse" / "Another Game" / "x.cfg") == "another game's",
        "break: MicroProse kept while another game's folder is in it");

  // 2, the move failing (the BattleTech name taken by a file): MicroProse's in use this start, tried again next.
  fresh();
  write(mp / "saves" / "A.SAV", "microprose");
  write(base / "BattleTech", "not a folder");
  s = setup::settle_user_folder(folder, preview.string());
  check(s.kind == setup::Settled::kMoveFailed && s.folder == old && !s.error.empty() &&
            read(mp / "saves" / "A.SAV") == "microprose" && setup::unmoved_folder(folder) == old,
        "break: a failed move keeps the MicroProse folder whole and in use");
  fs::remove(base / "BattleTech", ec);
  s = setup::settle_user_folder(folder, preview.string());
  check(s.kind == setup::Settled::kMoved && read(bt / "saves" / "A.SAV") == "microprose",
        "family: the next start tries the move again");

  // 3. Neither: the previews' folder copied in once.
  fresh();
  write(preview / "saves" / "B.SAV", "preview");
  s = setup::settle_user_folder(folder, preview.string());
  check(s.kind == setup::Settled::kCarried && s.files == 1 && read(bt / "saves" / "B.SAV") == "preview" &&
            fs::exists(bt / setup::kCarriedMarker) && read(preview / "saves" / "B.SAV") == "preview",
        "family: no BattleTech or MicroProse folder: the previews' copied in once, left as it was");

  // Nothing anywhere: nothing made.
  fresh();
  s = setup::settle_user_folder(folder, preview.string());
  check(s.kind == setup::Settled::kNew && !fs::exists(bt) && s.error.empty(), "family: nothing to settle: nothing made");
  fs::remove_all(base, ec);
}

// What recognise() says of a pick the walk found no copy in: one case each, "" when it is none of them. The other
// games' files are made here, a few bytes each, in the shape the recogniser judges (nothing of any game's).
void recognise_picks(const fs::path& work) {
  const fs::path base = work / "recognise";
  const auto has = [](const std::string& s, const std::string& w) { return s.find(w) != std::string::npos; };
  // Trailing words: the version at 8 from the end is 1 for MechWarrior 3, the one 12 from the end is 2 for Pirate's Moon.
  std::string mw3(64, 'x'), pm(64, 'x');
  for (int i = 0; i < 4; ++i) mw3[56 + i] = i == 0 ? 1 : 0, pm[52 + i] = i == 0 ? 2 : 0, pm[56 + i] = 9;
  write(base / "btech" / "BTECH.EXE", std::string(1000, 'x'));
  write(base / "mw2prj" / "MW2.PRJ", "PROJ the rest");
  write(base / "mw2cd" / "MECH2" / "MW2.PRJ", "PROJ the rest");
  write(base / "mw2data" / "Database.mw2", "x");
  write(base / "notmw2" / "MW2.PRJ", "another file");
  write(base / "mw3" / "zbd" / "reader.zbd", mw3);
  write(base / "pm" / "ZBD" / "READER.ZBD", pm);
  write(base / "othergame" / "zbd" / "reader.zbd", std::string(64, 'x'));
  write(base / "nothing" / "README.TXT", "x");
  write(base / "loose" / "README.TXT", "x");
  write(base / "both" / "MW2.PRJ", "PROJ the rest");
  write(base / "both" / "BTECH.EXE", std::string(1000, 'x'));

  const std::string unknown = setup::recognise((base / "btech").string());
  check(has(unknown, "BTECH.EXE was found there") && has(unknown, "1990-01-22") && !has(unknown, "another game"),
        "recognise: a BTECH.EXE of another revision says so");
  check(setup::recognise((base / "btech" / "BTECH.EXE").string()) == unknown, "recognise: the file picked itself says the same");
  for (const char* d : {"mw2prj", "mw2cd", "mw2data"})
    check(has(setup::recognise((base / d).string()), "That is MechWarrior 2, another game."),
          std::string("recognise: MechWarrior 2 by ") + d);
  check(has(setup::recognise((base / "mw3").string()), "That is MechWarrior 3, another game."), "recognise: MechWarrior 3");
  check(has(setup::recognise((base / "pm").string()), "Pirate's Moon, another game."), "recognise: Pirate's Moon");
  check(setup::recognise((base / "both").string()) == unknown, "recognise: the BTECH.EXE is named before another game's file");
  check(setup::recognise((base / "notmw2").string()).empty(), "break: an MW2.PRJ that is not one says nothing (the kit's sentence)");
  check(setup::recognise((base / "othergame").string()).empty(), "break: a reader.zbd of neither version says nothing");
  check(setup::recognise((base / "nothing").string()).empty(), "break: a folder with nothing known says nothing (the kit's sentence)");
  for (const std::string& odd : {(base / "absent").string(), std::string(), std::string("\0x", 2), (base / "nothing" / "README.TXT").string()})
    check(setup::recognise(odd).empty(), "break: an unreadable or absent pick says nothing and throws nothing");
#if REKIT_HAVE_LIBARCHIVE
  const fs::path zips = base / "zips";
  fs::create_directories(zips);
  const auto text = [&](const char* name, const std::string& in) { write(base / "src" / name, in); return (base / "src" / name); };
  make_zip(zips / "btech.zip", {{"GAMES/MECH/BTECH.EXE", text("b.bin", std::string(1000, 'x'))}});
  make_zip(zips / "mw2.zip", {{"cd/MECH2/MW2.PRJ", text("p.bin", "PROJ the rest")}});
  make_zip(zips / "mw3.zip", {{"MW3/zbd/reader.zbd", text("r.bin", mw3)}});
  make_zip(zips / "none.zip", {{"README.TXT", fs::path()}});
  check(setup::recognise((zips / "btech.zip").string()) == unknown, "recognise: in an archive, a BTECH.EXE of another revision");
  check(has(setup::recognise((zips / "mw2.zip").string()), "MechWarrior 2"), "recognise: in an archive, MechWarrior 2");
  check(has(setup::recognise((zips / "mw3.zip").string()), "MechWarrior 3"), "recognise: in an archive, MechWarrior 3");
  check(setup::recognise((zips / "none.zip").string()).empty(), "break: an archive with nothing known says nothing");
#endif
}

std::string own_program;  // argv[0]

// The launcher's record (ProgramRecord.h), one check or more for each rule.
void program_record(const fs::path& work) {
  const fs::path base = fs::weakly_canonical(work) / "record";
  const auto user = [&](const char* name) { return (base / "users" / name).string(); };
  const auto written = [](const std::string& u) { return fs::exists(fs::path(u) / setup::kProgramRecord); };
  const std::string program = (base / "place" / "mw1r").string();
  write(program, "x");
  setup::ProgramStart plain;
  plain.tag = "mw1r-v1.2.3", plain.self = program, plain.user = user("plain");

  for (const char* tag : {"mw1r-v1.0.0", "mw1r-v10.20.30"}) check(setup::release_tag(tag), std::string("a release's tag: ") + tag);
  for (const char* tag : {"", "dev", "1.0.0", "v1.0.0", "mw1-v1.0.0", "mw1r-v1.0", "mw1r-v1.0.0.0", "mw1r-v1.0.0-test", "mw1r-v1.0.0-3-gabcdef",
                          "mw1r-v1..0", "mw1r-v.1.0", "mw1r-v1.0.0.", "mw1r-v"})
    check(!setup::release_tag(tag), std::string("break: not a release's tag: \"") + tag + "\"");

  check(setup::record_program(plain) && written(plain.user), "record: a release's start writes it");
  check(read(fs::path(plain.user) / setup::kProgramRecord) ==
            "# Where this game is, for the BattleTech launcher (it links a copy installed without it).\ngame=mw1r\nprogram=" +
                program + "\nversion=mw1r-v1.2.3\n",
        "record: a comment, then game=, program= and version=");

  // Rewritten only when its contents change.
  const fs::path record = fs::path(plain.user) / setup::kProgramRecord;
  const auto old = fs::last_write_time(record) - std::chrono::hours(1);
  fs::last_write_time(record, old);
  check(!setup::record_program(plain) && fs::last_write_time(record) == old, "record: the same contents are left alone");
  setup::ProgramStart newer = plain;
  newer.tag = "mw1r-v1.2.4";
  check(setup::record_program(newer) && read(record).find("version=mw1r-v1.2.4\n") != std::string::npos, "record: a newer version rewrites it");

  const auto refused = [&](setup::ProgramStart s, const char* name, const std::string& what) {
    s.user = user(name);
    check(!setup::record_program(s) && !written(s.user), "break: " + what);
  };
  setup::ProgramStart s = plain;
  s.tag = "mw1r-v1.2.3-5-gabcdef0";
  refused(s, "dev", "a build that is no release records nothing");
  s = plain, s.tag = "";
  refused(s, "untagged", "an untagged build records nothing");
  s = plain, s.hidden = true;
  refused(s, "hidden", "a hidden start records nothing");
  s = plain, s.self = "";
  refused(s, "unknown", "a program that can't tell its file records nothing");
  s = plain, s.self = program + "\nversion=x";
  refused(s, "newline", "a path that would break the record's lines records nothing");
  s = plain, s.user = "";
  check(!setup::record_program(s), "break: no user folder, nothing recorded");
  s = plain, s.self = "/private/var/folders/x/AppTranslocation/y/d/MW1.app/Contents/MacOS/mw1r";
  refused(s, "translocated", "a copy under App Translocation records nothing");

  // The launcher's own copy: its mark in a folder above the program.
  const fs::path installed = base / "installed";
  write(installed / "game.app" / "Contents" / "MacOS" / "mw1r", "x");
  s = plain, s.self = (installed / "game.app" / "Contents" / "MacOS" / "mw1r").string();
  s.user = user("unmarked");
  check(setup::record_program(s), "record: the same layout without the launcher's mark is recorded");
  write(installed / setup::kLauncherMark, "game=mw1r\n");
  check(setup::launchers_own(s.self) && !setup::launchers_own(program), "launchers_own: by the mark in a folder above");
  refused(s, "launchers", "a copy the launcher installed records nothing");

  // An AppImage: its file, and only from its own mount.
  const fs::path image = base / "Apps" / "MW1.AppImage", mount = base / "mount";
  write(image, "x");
  s = plain, s.appimage = image.string(), s.appdir = mount.string(), s.self = mount.string() + "/usr/bin/mw1r";
  s.user = user("appimage");
  check(setup::record_program(s) && read(fs::path(s.user) / setup::kProgramRecord).find("program=" + image.string() + "\n") != std::string::npos,
        "record: an AppImage names its file, not its mount");
  s.self = program, s.user = user("inherited");
  check(setup::record_program(s) && read(fs::path(s.user) / setup::kProgramRecord).find("program=" + program + "\n") != std::string::npos,
        "record: another AppImage's variables, inherited, change nothing");
  s.self = mount.string() + "2/mw1r", s.user = user("sibling");
  check(setup::record_program(s) && read(fs::path(s.user) / setup::kProgramRecord).find("program=" + mount.string() + "2/mw1r\n") != std::string::npos,
        "record: a folder whose name only starts like the mount is not the mount");
  s.self = mount.string() + "/usr/bin/mw1r", s.appimage = (base / "gone.AppImage").string();
  refused(s, "gone", "an AppImage that is gone records nothing");
  write(base / "Apps" / setup::kLauncherMark, "game=mw1r\n");
  s.appimage = image.string();
  refused(s, "launchersimage", "an AppImage in the launcher's folder records nothing");

  check(fs::equivalent(setup::self_path(), fs::path(own_program)), "self_path: this test's own file");
}

void game_free(const fs::path& work) {
  // The player's folder's name, without making it.
  const std::string pf = setup::pref_folder(rekit::family().folder, setup::kApplication);
  check(pf.find("BattleTech") != std::string::npos && pf.find("MicroProse") == std::string::npos &&
            pf.find("MechWarrior 1 Rebuild") != std::string::npos,
        "the player's folder is BattleTech/MechWarrior 1 Rebuild");

  // The carry-over: copies, never overwrites, once only, the old folder left as it was.
  const fs::path old = work / "old", now = work / "new";
  write(old / "MechWarrior.ini", "game_folder=/old/place\n");
  write(old / "story" / "import.json", "{}");
  write(old / "saves" / "A.SAV", "old save");
  write(old / "mechwarrior.log", "an old log");
  write(now / "saves" / "A.SAV", "the player's newer save");
  setup::Carried c = setup::carry_over(old.string(), now.string());
  check(c.done && c.files == 2 && c.error.empty(), "carry-over copies the two files the new folder lacks");
  check(read(now / "saves" / "A.SAV") == "the player's newer save", "break: carry-over never overwrites a file");
  check(!fs::exists(now / "mechwarrior.log"), "carry-over leaves the old log behind");
  check(read(old / "saves" / "A.SAV") == "old save" && fs::exists(old / "MechWarrior.ini"), "the old folder is left as it was");
  fs::remove(now / "MechWarrior.ini");
  c = setup::carry_over(old.string(), now.string());
  check(!c.done && !fs::exists(now / "MechWarrior.ini"), "break: a second carry-over copies nothing (the marker)");
  check(!setup::carry_over((work / "absent").string(), (work / "new2").string()).done && !fs::exists(work / "new2"),
        "no old folder: nothing made");

  family_folder(work / "family");
  recognise_picks(work);
  program_record(work);

  // MechWarrior.ini's game_folder.
  write(work / "ini" / "MechWarrior.ini", "; a comment\ncombat_speed=2\n  game_folder = /some/where  \n");
  check(setup::remembered_folder((work / "ini").string()) == "/some/where", "game_folder read from MechWarrior.ini");
  check(setup::remembered_folder((work / "absent").string()).empty(), "no MechWarrior.ini: no game_folder");

  // Folders that are not the game.
  write(work / "notgame" / "README.TXT", "x");
  write(work / "fake" / "BTECH.EXE", std::string(1000, 'x'));
  check(setup::check_install((work / "notgame").string(), false).state == rekit::Status::kMissing, "a folder without BTECH.EXE: missing");
  check(setup::check_install((work / "fake").string(), false).state == rekit::Status::kMissing, "break: a BTECH.EXE of another size: missing");
  check(setup::btech_revision(std::vector<uint8_t>(174267, 0)).empty(), "break: zeros of BTECH's size are not a revision");

  // --status's answer with nothing set up: missing, the story pending, and nothing written.
  const fs::path user = work / "status-user";
  const rekit::Status st = setup::status("", user.string(), (work / "notgame").string(), "test");
  check(st.game == "mech1" && st.state == rekit::Status::kMissing, "status: mech1, missing");
  check(st.pending.size() == 1 && st.pending[0] == "story import", "status: the story import pending");
  check(!fs::exists(user), "break: status writes nothing (the player's folder not made)");
  check(rekit::status_json(st).find("\"game\": \"mech1\"") != std::string::npos || rekit::status_json(st).find("\"game\":\"mech1\"") != std::string::npos,
        "status JSON names mech1");
}

std::string sha_of(const std::string& text) {
  return mw1o::support::sha256_hex({reinterpret_cast<const uint8_t*>(text.data()), text.size()});
}
std::string joined(const std::vector<std::string>& v) {
  std::string out;
  for (const std::string& s : v) out += (out.empty() ? "" : " ") + s;
  return out;
}

// The file check (FileCheck.h) on made-up files and a made-up table.
void files_game_free(const fs::path& work) {
  using When = setup::GameFile::When;
  const std::string a = "the first", b = "the second", c = "the third", d = "the fourth", hurt = "the fxurth";
  const std::string sa = sha_of(a), sb = sha_of(b), sc = sha_of(c), sd = sha_of(d), sh = sha_of(hurt);
  const std::vector<setup::GameFile> files = {
      {"A.DAT", uint32_t(a.size()), sa.c_str(), When::kStart, "nothing starts"},
      {"B.DAT", uint32_t(b.size()), sb.c_str(), When::kPlay, "a battle stops"},
      {"C.DAT", uint32_t(c.size()), sc.c_str(), When::kPlay, "a battle stops"},
      {"D.DAT", uint32_t(d.size()), sd.c_str(), When::kSome, "a look stops"},
      {"E.EXE", uint32_t(a.size()), sa.c_str(), When::kImport, "no import"},
  };
  const std::vector<setup::KnownDamage> damage = {{"D.DAT", uint32_t(hurt.size()), sh.c_str()}};
  const fs::path dir = work / "files";
  const auto look = [&](bool imported = false) { return setup::check_folder(dir.string(), imported, files, damage); };
  write(dir / "A.DAT", a), write(dir / "b.dat", b), write(dir / "C.Dat", c), write(dir / "D.DAT", d), write(dir / "E.EXE", a);
  write(dir / "SAVED.GAM", "whatever"), write(dir / "sub" / "A.DAT", "another");
  setup::FilesReport r = look();
  check(r.all_known() && setup::files_note(r).empty() && setup::files_log(r) == "files: all known" && setup::files_status_note(r).empty(),
        "files: every one known, in any case; unlisted ones and folders below ignored; nothing said");
  fs::remove(dir / "A.DAT"), fs::remove(dir / "b.dat"), fs::remove(dir / "C.Dat");
  fs::create_directories(dir / "C.DAT");  // a folder of a listed name is no such file
  write(dir / "D.DAT", hurt);
  r = look();
  check(joined(r.missing) == "A.DAT B.DAT C.DAT" && joined(r.damaged) == "D.DAT" && r.different.empty(),
        "files: missing (a folder of the name too), and known damaged by its bytes");
  check(r.effects == std::vector<std::string>{"nothing starts", "a battle stops", "a look stops"}, "files: what fails, each once");
  std::string note = setup::files_note(r);
  check(note == "Missing: A.DAT, B.DAT, C.DAT. Known to be damaged: D.DAT. As it is, nothing starts; a battle stops and 1 more. "
                "It can't be played without them: choose another copy.", "files: the note: " + note);
  check(setup::files_pick_note(r) == "3 files missing, D.DAT damaged: nothing starts, and more. It can't be played without them.", "files: beside INSTALL, in short");
  check(setup::files_status_note(r) == "Missing, damaged or different: A.DAT, B.DAT, C.DAT and 1 more.", "files: --status' line");
  // Different: the same length, another length, empty. Never called damaged.
  write(dir / "A.DAT", "the fixst"), write(dir / "B.DAT", b + " and more"), fs::remove(dir / "C.DAT"), write(dir / "C.DAT", "");
  write(dir / "D.DAT", d);
  r = look();
  note = setup::files_note(r);
  check(joined(r.different) == "A.DAT B.DAT C.DAT" && r.missing.empty() && r.damaged.empty() && r.effects.empty(), "files: three differ");
  check(note == "3 files differ from the copies this program knows: A.DAT, B.DAT, C.DAT. You can continue. A changed or different edition "
                "may still work." && note.find("amage") == std::string::npos, "break: what differs is not called damaged");
  check(setup::files_pick_note(r) == "3 files differ from the copies this program knows. A changed or different edition may still work. "
                                     "You can continue.", "files: beside INSTALL, only different ones");
  write(dir / "D.DAT", "x");
  r = look();
  check(setup::files_note(r).find("4 files differ from the copies this program knows: A.DAT, B.DAT, C.DAT and 1 more.") == 0 &&
            setup::files_log(r).find("A.DAT, B.DAT, C.DAT, D.DAT") != std::string::npos, "files: three names on the screen, all in the log");
  // The known damage is a name's: the same bytes elsewhere differ.
  write(dir / "A.DAT", a), write(dir / "B.DAT", b), write(dir / "C.DAT", c), write(dir / "D.DAT", d);
  fs::remove(dir / "E.EXE");
  check(joined(look().missing) == "E.EXE" && look(true).all_known(), "files: one only the import reads, not asked for once imported");
  write(dir / "E.EXE", hurt);
  check(joined(look().different) == "E.EXE", "break: another file's damage is not this one's");
  r = setup::check_folder((work / "nowhere").string(), false, files, damage);
  check(!r.unchecked.empty() && !r.all_known() && setup::files_note(r).find("weren't checked") != std::string::npos &&
            setup::files_status_note(r).empty(), "break: a folder that can't be read isn't called missing files");
  check(!setup::check_found(rekit::Found{}, false).unchecked.empty(), "break: no find, nothing checked");
  check(setup::game_files().size() == 117 && setup::known_damage().size() == 1, "files: 117 listed, 1 known damaged");
}

// And on the real copies: MW1O_GAME whole; MW1O_BTECH_REFERENCE's folder, the copy with the damaged bank.
void files_with_game(const fs::path& work, const fs::path& game) {
  fs::create_directories(work);
  const auto start = std::chrono::steady_clock::now();
  setup::FilesReport r = setup::check_folder(game.string(), false);
  const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
  char took[32];
  std::snprintf(took, sizeof took, "%.1f ms", ms);
  check(r.all_known(), "files: MW1O_GAME's are all known (" + std::string(took) + "): " + setup::files_log(r));
  const char* ref = std::getenv("MW1O_BTECH_REFERENCE");
  const fs::path old = ref ? fs::path(ref).parent_path() : fs::path();
  if (ref && !rekit::any_case_path(old.string(), "PHAPCK.TBL").empty()) {
    r = setup::check_folder(old.string(), false);
    check(joined(r.damaged) == "PHAPCK.TBL" && r.missing.empty() && r.different.empty() &&
              joined(r.effects) == "a battle with a Phoenix Hawk stops", "files: the 1989 copy: PHAPCK.TBL known to be damaged, no other");
  } else {
    std::printf("skip the 1989 copy's files: MW1O_BTECH_REFERENCE's folder doesn't hold them\n");
  }
#if REKIT_HAVE_LIBARCHIVE
  // The same in a zip, the game a folder down: one changed, one missing there and in another folder.
  std::vector<std::pair<std::string, fs::path>> entries;
  for (const setup::GameFile& f : setup::game_files())
    if (std::string(f.name) != "MECH.MUS" && std::string(f.name) != "TERPCK.GI")
      entries.push_back({std::string("g/MECHWAR/") + f.name, rekit::any_case_path(game.string(), f.name)});
  for (const char* exe : {"BTECH.EXE", "MW_MAIN.EXE"})
    entries.push_back({std::string("g/MECHWAR/") + exe, rekit::any_case_path(game.string(), exe)});
  entries.push_back({"g/MECH.MUS", rekit::any_case_path(game.string(), "MECH.MUS")});
  entries.push_back({"g/MECHWAR/TERPCK.GI", {}});
  const fs::path zip = work / "files.zip";
  check(make_zip(zip, entries), "a zip of the files built in the work folder");
  const rekit::Found f = rekit::find_source(zip.string(), setup::rules());
  r = setup::check_found(f, false);
  check(f.root == "g/MECHWAR/" && joined(r.missing) == "MECH.MUS" && joined(r.different) == "TERPCK.GI" && r.damaged.empty(),
        "files: a zip: one missing, one different: " + setup::files_log(r));
  // Break: a zip cut short is not called a copy with files missing.
  rekit::Found cut = f;
  cut.path = (work / "cut.zip").string();
  write(cut.path, read(zip).substr(0, 4000));
  r = setup::check_found(cut, false);
  check(!r.unchecked.empty() && r.missing.empty(), "break: a zip cut short isn't judged: " + setup::files_log(r));
  std::ofstream(work / "big.zip", std::ios::binary).seekp(static_cast<std::streamoff>(setup::kMaxCheckedArchive)).put('x');
  cut.path = (work / "big.zip").string();
  r = setup::check_found(cut, false);
  check(r.unchecked == "the archive is over 64 MB", "break: an archive past 64 MB isn't read");
#endif
}

void with_game(const fs::path& work, const char* game_env, const char* ref_env, const char* r1990_env) {
  const fs::path game = game_env, ref = ref_env, r1990 = r1990_env;
  const fs::path main_exe = rekit::any_case_path(game.string(), "MW_MAIN.EXE");
  check(!main_exe.empty(), "MW1O_GAME holds MW_MAIN.EXE");
  auto bytes = [](const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    return std::vector<uint8_t>(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
  };
  const std::string v_ref = setup::btech_revision(bytes(ref)), v_1990 = setup::btech_revision(bytes(r1990));
  check(!v_ref.empty() && !v_1990.empty() && v_ref != v_1990, "both revisions judged, each its own (" + v_ref + ", " + v_1990 + ")");

  // A copy in a folder, a level down inside the folder picked: found, installed (copied), the original kept.
  const fs::path picked = work / "picked", copy = picked / "MECHWAR";
  fs::create_directories(copy);
  fs::copy_file(r1990, copy / "BTECH.EXE");
  fs::copy_file(main_exe, copy / "MW_MAIN.EXE");
  const auto put_data = [&game](const fs::path& into) {  // every other file the program opens: a copy that plays
    for (const setup::GameFile& g : setup::game_files())
      if (const std::string at = rekit::any_case_path(game.string(), g.name); !at.empty()) fs::copy_file(at, into / g.name);
  };
  put_data(copy);
  write(copy / "SAVED.DAT", "x");
  write(copy / "nev_univ.exe", "a stand-in");  // left out by name, without case
  check(setup::game_in(picked.string()) == copy.string(), "game_in finds the copy a level down");
  rekit::Found f = rekit::find_source(copy.string(), setup::rules());
  check(f.kind == rekit::Found::kInstall && f.game == "mech1" && f.version == v_1990, "find_source: the folder is mech1 " + v_1990);
  const rekit::Found by_program = rekit::find_source((copy / "MW_MAIN.EXE").string(), setup::rules());
  check(by_program.kind == rekit::Found::kInstall, "a pick of MW_MAIN.EXE stands for its folder");
  check(setup::recognise(copy.string()).empty() && setup::recognise((copy / "BTECH.EXE").string()).empty(),
        "break: a copy of the game is nothing to recognise");
  const fs::path out = work / "user" / "install";
  setup::Installed r = setup::install(f, out.string());
  check(r.ok && setup::check_install(out.string(), false).state == rekit::Status::kReady, "installed from a folder: ready");
  check(fs::exists(copy / "BTECH.EXE") && fs::exists(copy / "SAVED.DAT"), "the player's folder is left as it was");
  check(fs::exists(out / setup::kInstallMarker), "our install carries its marker");
  check(!fs::exists(out / "nev_univ.exe") && !fs::exists(out / "NEV_UNIV.EXE") && fs::exists(copy / "nev_univ.exe"),
        "a folder's NEV_UNIV.EXE is left out of the install, and left where it was");

  // Installing again replaces our own install.
  r = setup::install(f, out.string());
  check(r.ok, "installing again replaces our own install");
  // Again with the kit's list of what is the game's (BT-200): a file the player added stays in its place, one they
  // changed goes to "kept files", the game's own in its place; twice, nothing more moves.
  {
    std::string why;
    check(rekit::write_manifest(out.string(), {}, nullptr, &why), "the list of the game's files is written");
    write(out / "MINE.TXT", "the player's");
    write(out / "MW_MAIN.EXE", "changed");
    for (int round = 0; round < 2; ++round) {
      r = setup::install(f, out.string());
      check(r.ok && read(out / "MINE.TXT") == "the player's" && read(out / rekit::kKeptFolder / "MW_MAIN.EXE") == "changed" &&
                read(out / "MW_MAIN.EXE") == read(copy / "MW_MAIN.EXE"),
            "installing again keeps the player's own files");
      rekit::write_manifest(out.string(), {}, nullptr, &why);
    }
  }

  // Break: a folder that is not ours where the install goes is refused and left alone.
  const fs::path theirs = work / "theirs";
  write(theirs / "LETTER.TXT", "the player's");
  r = setup::install(f, theirs.string());
  check(!r.ok && read(theirs / "LETTER.TXT") == "the player's" && !fs::exists(theirs.string() + ".new"),
        "break: a folder that is not ours is never replaced");
  write(work / "blocked.new" / "X", "the player's");
  r = setup::install(f, (work / "blocked").string());
  check(!r.ok && fs::exists(work / "blocked.new" / "X"), "break: a .new folder that is not ours is left alone");

  // Break: a folder copy killed part way (its staging folder as it was then, put back) doesn't stop the next one.
  {
    const fs::path kout = work / "kuser" / "install", knew = work / "kuser" / "install.new", kept = work / "killed";
    int steps = 0;
    r = setup::install(f, kout.string(), [&](double, const std::string&) {
      if (++steps == 2) fs::copy(knew, kept, fs::copy_options::recursive);
      return steps < 2;
    });
    check(r.cancelled && !fs::exists(knew) && !fs::exists(kout), "a folder copy cancelled part way leaves nothing");
    check(fs::exists(kept / setup::kInstallMarker) && count_files(kept) > 1, "part way, its folder is already marked");
    fs::rename(kept, knew);
    rekit::Found half = f;
    half.path = (knew / "copy").string();
    r = setup::install(half, kout.string());
    check(!r.ok && fs::exists(knew / "copy"), "break: the half copy itself picked: refused, not deleted");
    r = setup::install(f, kout.string());
    check(r.ok && !fs::exists(knew) && fs::exists(kout / setup::kInstallMarker) && !fs::exists(kout / "copy") && fs::exists(kout / "BTECH.EXE"),
          "after a killed copy, the next install succeeds");
    // One an older version left, with no marker: refused, whole, and the message names it. (Beside is only for an
    // install folder that isn't there: one that is is filled inside, below.)
    fs::remove_all(kout);
    write(knew / "BTECH.EXE", "half of it");
    r = setup::install(f, kout.string());
    check(!r.ok && r.error.find("The folder " + knew.string() + " is in the way") == 0 && read(knew / "BTECH.EXE") == "half of it" &&
              !fs::exists(kout), "break: an unmarked leftover is refused, named and not touched");
    fs::remove_all(knew);
    fs::create_directories(knew);  // an empty one is made use of: there is nothing of the player's in it
    r = setup::install(f, kout.string());
    check(r.ok && !fs::exists(knew), "an empty leftover is no obstacle");
    fs::remove_all(kout);
    write(knew, "a file");
    r = setup::install(f, kout.string());
    check(!r.ok && read(knew) == "a file", "break: a file in its place is refused and kept");
  }

  // One install at a time into a folder; what is at the lock's name is never the player's to lose.
  {
    const fs::path lout = work / "luser" / "install", file = work / "luser" / "install.lock";
    bool held = false, second_ran = false;
    setup::Installed second;
    r = setup::install(f, lout.string(), [&](double, const std::string&) {
      if (!second_ran) second_ran = true, held = fs::exists(file), second = setup::install(f, lout.string());
      return true;
    });
    check(r.ok && second_ran && held, "an install holds its lock and finishes");
    check(!second.ok && !second.cancelled && second.error.find("Another setup is copying the game into " + lout.string()) == 0,
          "break: a second install into the same folder meanwhile is refused");
    check(!fs::exists(file) && fs::exists(lout / "BTECH.EXE"), "the lock's file is gone after");
    // With the install folder there, its lock is inside it (rekit::fill_lock): nothing is written beside it.
    const fs::path inner = lout / rekit::kFillLock;
    check(fs::path(rekit::fill_lock(lout.string())) == inner, "with the folder there, the lock is inside it");
    write(inner, "");
    r = setup::install(f, lout.string());
    check(r.ok && !fs::exists(inner) && !fs::exists(file), "an empty lock file nobody holds (a killed run's) stops nothing");
    write(inner, "the player's");
    r = setup::install(f, lout.string());
    check(!r.ok && r.error.find("The file " + inner.string() + " is in the way") == 0 && read(inner) == "the player's",
          "break: a file with something in it at the lock's name is refused, named and not touched");
    fs::remove(inner);
    r = setup::install(f, lout.string(), [](double, const std::string&) { return false; });
    check(r.cancelled && !fs::exists(inner) && !fs::exists(file), "a cancelled install leaves no lock file");
  }

#if !defined(_WIN32)
  // An install folder that is there, in a folder the setup can't write (an all-users Setup's {app}, where only
  // install\ is the player's to change): filled inside it, the folder itself kept, nothing written beside it.
  {
    const fs::path app = work / "allusers", aout = app / "install";
    fs::create_directories(aout);
    fs::permissions(app, fs::perms::owner_read | fs::perms::owner_exec | fs::perms::group_read | fs::perms::group_exec |
                             fs::perms::others_read | fs::perms::others_exec);
    struct stat before {}, after {};
    ::stat(aout.c_str(), &before);
    r = setup::install(f, aout.string());
    ::stat(aout.c_str(), &after);
    const auto beside = [&] { return std::distance(fs::directory_iterator(app), fs::directory_iterator()); };
    check(r.ok && fs::exists(aout / "BTECH.EXE") && fs::exists(aout / setup::kInstallMarker), "set up inside a Setup's install folder");
    check(before.st_ino == after.st_ino && beside() == 1, "the install folder itself is kept, and nothing is written beside it");
    check(!fs::exists(aout / rekit::kFillStage) && !fs::exists(aout / rekit::kFillOld) && !fs::exists(aout / rekit::kFillMark) &&
              !fs::exists(aout / rekit::kFillLock), "none of the put-in-place's own names are left");
    r = setup::install(f, aout.string());
    ::stat(aout.c_str(), &after);
    check(r.ok && before.st_ino == after.st_ino && beside() == 1 && fs::exists(aout / "BTECH.EXE"),
          "an older copy of ours there is replaced inside the same folder");
    fs::permissions(app, fs::perms::owner_all);
  }
#endif

  // Incomplete without MW_MAIN.EXE until the story is imported.
  fs::remove(rekit::any_case_path(out.string(), "MW_MAIN.EXE"));
  check(setup::check_install(out.string(), false).state == rekit::Status::kIncomplete, "no MW_MAIN.EXE before the import: incomplete");
  check(setup::check_install(out.string(), true).state == rekit::Status::kReady, "no MW_MAIN.EXE after the import: ready");
  // Incomplete without a file the program opens (finding 2); the import's own only until the import.
  {
    const std::string cockpit = rekit::any_case_path(out.string(), "COCKPIT.BMP");
    const std::string kept = (work / "COCKPIT.BMP.kept").string();
    fs::rename(cockpit, kept);
    const setup::Check c = setup::check_install(out.string(), true);
    check(c.state == rekit::Status::kIncomplete && c.missing.size() == 1 &&
              c.missing[0] == "files the game needs are missing: COCKPIT.BMP",
          "a data file missing (COCKPIT.BMP): incomplete, named (" + (c.missing.empty() ? std::string() : c.missing[0]) + ")");
    fs::rename(kept, cockpit);
    const std::string ega = rekit::any_case_path(out.string(), "MW_EGA.EXE");
    fs::rename(ega, kept);
    const setup::Check before = setup::check_install(out.string(), false);
    check(before.state == rekit::Status::kIncomplete && !before.missing.empty() &&
              before.missing.back() == "files the game needs are missing: MW_EGA.EXE",
          "the import's MW_EGA.EXE missing before it: incomplete, named");
    check(setup::check_install(out.string(), true).state == rekit::Status::kReady, "and after it: ready");
    fs::rename(kept, ega);
  }
  // Choosing again: the search passes over the copies it is told of.
  const fs::path drop = work / "drop";
  fs::create_directories(drop);
  for (const char* n : {"MechWarrior", "MECHWAR"}) {
    fs::create_directories(drop / n);
    fs::copy_file(r1990, drop / n / "BTECH.EXE");
    fs::copy_file(main_exe, drop / n / "MW_MAIN.EXE");
  }
  const std::string one = setup::find_other_install({}, "", drop.string());
  const std::string two = setup::find_other_install({one}, "", drop.string());
  check(!one.empty() && !two.empty() && !fs::equivalent(one, two), "choosing again: the search passes over the copy in use");
  check(setup::find_other_install({one, two}, "", drop.string()).rfind(drop.string(), 0) != 0, "break: all known, none of them found");

  // status: the player's own install found, ready, nothing written beyond what is there.
  const size_t before = count_files(work / "user");
  const rekit::Status st = setup::status("", (work / "user").string(), (work / "notgame").string(), "test");
  check(st.state == rekit::Status::kIncomplete && fs::path(st.where).lexically_normal() == out.lexically_normal(), "status: the player's install found (incomplete without MW_MAIN.EXE)");
  check(count_files(work / "user") == before, "break: status wrote nothing in the player's folder");
  // What the player is told of the edition: the 1989 release by its year, never by this program's name for it.
  check(st.data == "1990-01-22", "status: the copy is 1990-01-22");
  const fs::path user_1989 = work / "user-1989";
  fs::create_directories(user_1989 / "install");
  fs::copy_file(ref, user_1989 / "install" / "BTECH.EXE");
  fs::copy_file(main_exe, user_1989 / "install" / "MW_MAIN.EXE");
  put_data(user_1989 / "install");  // the two copies hold the same data files
  const rekit::Status st_1989 = setup::status("", user_1989.string(), (work / "notgame").string(), "test");
  check(st_1989.state == rekit::Status::kReady && st_1989.data == "1989", "status: the copy is 1989 (" + st_1989.data + ")");

#if REKIT_HAVE_LIBARCHIVE
  // A download: the game a folder down in a zip, with an entry trying to climb out.
  const fs::path zip = work / "MechWarrior_1989.zip";
  check(make_zip(zip, {{"mechwarrior/MECHWAR/BTECH.EXE", ref},
                       {"mechwarrior/MECHWAR/MW_MAIN.EXE", main_exe},
                       {"mechwarrior/MECHWAR/NEV_UNIV.EXE", {}},
                       {"mechwarrior/MECHWAR/../../ESCAPE.TXT", {}},
                       {"mechwarrior/OTHER.TXT", {}}}),
        "a zip built in the work folder");
  f = rekit::find_source(zip.string(), setup::rules());
  check(f.kind == rekit::Found::kInstall && f.version == v_ref && f.root == "mechwarrior/MECHWAR/", "find_source: the zip holds mech1 " + v_ref);
  const fs::path zout = work / "zuser" / "install";
  r = setup::install(f, zout.string());
  check(r.ok && setup::check_install(zout.string(), false).state == rekit::Status::kIncomplete,
        "installed from a zip: in, and incomplete (the zip holds only the two programs)");
  check(!fs::exists(work / "ESCAPE.TXT") && !fs::exists(work / "zuser" / "ESCAPE.TXT") && !fs::exists(zout / "OTHER.TXT"),
        "break: nothing outside the game's folder in the zip is written");
  check(fs::exists(zip), "the zip is left as it was");
  check(!fs::exists(zout / "NEV_UNIV.EXE"), "a zip's NEV_UNIV.EXE is left out of the install");
  // Break: a zip with a BTECH.EXE of no known revision.
  const fs::path bad = work / "bad.zip";
  make_zip(bad, {{"MECHWAR/BTECH.EXE", {}}});
  check(rekit::find_source(bad.string(), setup::rules()).kind == rekit::Found::kNothing, "break: a zip whose BTECH.EXE is not the game");
#else
  std::printf("skip archives: this build has no libarchive\n");
#endif
}

// The game's marker and the kit's put in place (BT-200), as install() calls it, on made-up files: a second copy put in
// keeps a file the player added and one they changed.
void own_files_kept(const fs::path& work) {
  const fs::path out = work / "install";
  std::error_code ec;
  std::string why;
  const auto copy_in = [&] {
    const fs::path stage = rekit::stage_folder(out.string());
    write(stage / setup::kInstallMarker, "made up");
    write(stage / "DATA" / "A.DAT", "the game's");
    write(stage / "GAME.EXE", "the game");
    const bool in = stage == fs::path(out.string() + ".new") ? rekit::swap_in_folder(stage.string(), out.string(), setup::kInstallMarker, ec)
                                                             : rekit::put_in_folder(stage.string(), out.string(), setup::kInstallMarker, ec);
    return in && rekit::write_manifest(out.string(), {}, nullptr, &why);
  };
  check(copy_in(), "made up: put in place");
  write(out / "DATA" / "MINE.DAT", "the player's");
  write(out / "GAME.EXE", "changed");
  for (int round = 0; round < 2; ++round)
    check(copy_in() && read(out / "DATA" / "MINE.DAT") == "the player's" && read(out / rekit::kKeptFolder / "GAME.EXE") == "changed" &&
              read(out / "GAME.EXE") == "the game",
          "made up: put in place again, the player's own files kept");
}

}  // namespace

std::string text_of(const fs::path& p) {
  std::ifstream in(p, std::ios::binary);
  return std::string(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
}

// The original's own saves brought into the player's folder (setup::import_dos_saves): stand-in bytes, no game's.
// The player's folder under an account name outside ASCII (Zoë, 日本): the carry checks each copy by
// its path itself (rekit::sha256_path_hex), so it works wherever the folder is.
void dos_saves_unicode(const fs::path& work) {
  using K = setup::ImportedSave;
  const fs::path base = work / fs::path(u8"Zo\u00eb \u65e5\u672c"), game = base / "MECHWAR", user = base / "user";
  const auto utf8 = [](const fs::path& p) { const auto u = p.u8string(); return std::string(u.begin(), u.end()); };
  fs::create_directories(user);
  write(game / "A.GAM", "campaign a");
  const std::vector<K> r = setup::import_dos_saves(utf8(game), utf8(user));
  check(r.size() == 1 && r[0].kind == K::kCopied && text_of(user / "A.GAM") == "campaign a",
        "a save copied into a player's folder named with \u00e9 and \u65e5\u672c, its copy checked");
  check(setup::import_dos_saves(utf8(game), utf8(user)).empty(), "and recorded there: not looked at again");
}

void dos_saves(const fs::path& work) {
  using K = setup::ImportedSave;
  const fs::path game = work / "MECHWAR", user = work / "user";
  fs::create_directories(game / "SUB.GAM");  // a folder by a save's name: not a save
  fs::create_directories(user);
  write(game / "A.GAM", "campaign a");
  write(game / "b.gam", "campaign b, the original's");
  write(game / "C.GAM", "campaign c");
  write(game / "LONGNAME9.GAM", "not 8.3");
  write(game / "DATA.DEF", "not a save");
  write(user / "B.GAM", "campaign b, the player's own here");
  write(user / "C.GAM", "campaign c");
  auto kind = [](const std::vector<K>& r, const std::string& name) {
    for (const K& k : r)
      if (k.name == name) return static_cast<int>(k.kind);
    return -1;
  };
  std::vector<K> r = setup::import_dos_saves(game.string(), user.string());
  check(r.size() == 3, "three saves looked at (A.GAM, b.gam, C.GAM; not a 9-letter name, a folder or DATA.DEF)");
  check(kind(r, "A.GAM") == K::kCopied && text_of(user / "A.GAM") == "campaign a", "A.GAM copied into the player's folder");
  check(kind(r, "b.gam") == K::kKeptYours && text_of(user / "B.GAM") == "campaign b, the player's own here",
        "a different save by that name (in another case) is kept, never written over");
  check(kind(r, "C.GAM") == K::kSame, "the same save already there: nothing copied");
  check(text_of(game / "A.GAM") == "campaign a" && text_of(game / "b.gam") == "campaign b, the original's",
        "the originals are left where they were");
  check(!fs::exists(user / "A.GAM.part") && !fs::exists(user / "LONGNAME9.GAM") && !fs::exists(user / "DATA.DEF"),
        "no part file left, nothing else copied");
  check(setup::import_dos_saves(game.string(), user.string()).empty(), "a second start looks at none of them again");
  fs::remove(user / "A.GAM");
  check(setup::import_dos_saves(game.string(), user.string()).empty() && !fs::exists(user / "A.GAM"),
        "a save the player deleted here doesn't come back");
  write(game / "A.GAM", "campaign a, played on in DOS");
  r = setup::import_dos_saves(game.string(), user.string());
  check(r.size() == 1 && kind(r, "A.GAM") == K::kCopied && text_of(user / "A.GAM") == "campaign a, played on in DOS",
        "one the DOS game changed after is looked at again");
  check(setup::import_dos_saves(user.string(), user.string()).empty(), "a game folder that is the player's folder: nothing");
  check(setup::import_dos_saves((work / "gone").string(), user.string()).empty(), "a game folder that isn't there: nothing");
}

int main(int argc, char** argv) {
  if (argc != 2) return std::fprintf(stderr, "usage: setup_test <work folder>\n"), 2;
  rekit::use_family(rekit::kBattleTechFamily);
  rekit::register_disc_images();
  const std::vector<rekit_test::RealPlace> real = rekit_test::watch({"MechWarrior 1 Rebuild"});
  const rekit_test::UserFolders own(fs::path(argv[1]).parent_path() / (fs::path(argv[1]).filename().string() + "-home"));
  if (!own.ok()) return std::fprintf(stderr, "refused: %s\n", own.why().c_str()), 1;
  const fs::path work = argv[1];
  own_program = argv[0];
  std::error_code ec;
  fs::remove_all(work, ec);  // the test's own folder (the build dir's setup_work)
  fs::create_directories(work);
  own_files_kept(work / "again");
  if (std::getenv("SETUP_TEST_AGAIN_ONLY")) return std::printf("again only (%d failed)\n", g_failures), g_failures ? 1 : 0;  // nothing that looks for a copy
  game_free(work / "free");
  dos_saves(work / "dos-saves");
  dos_saves_unicode(work / "dos-saves-unicode");
  files_game_free(work / "free");
  const char* game = std::getenv("MW1O_GAME");
  const char* ref = std::getenv("MW1O_BTECH_REFERENCE");
  const char* r1990 = std::getenv("MW1O_BTECH_1990");
  if (game && ref && r1990) with_game(work / "game", game, ref, r1990);
  else std::printf("skip the game parts: MW1O_GAME, MW1O_BTECH_REFERENCE and MW1O_BTECH_1990 not all set\n");
  if (game) files_with_game(work / "game-files", game);
  fs::remove_all(work, ec);  // nothing of the game's kept
  for (const std::string& c : rekit_test::changed(real)) ++g_failures, std::fprintf(stderr, "FAILED a real user folder changed: %s\n", c.c_str());
  std::printf("%s (%d failed)\n", g_failures ? "FAILED" : "passed", g_failures);
  return g_failures ? 1 : 0;
}
