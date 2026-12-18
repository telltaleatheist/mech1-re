#include "SDLSetup.h"
#include "SDLBackend.h"
#include "SDLMenu.h"
#include "SDLNotice.h"
#include "Setup/FileCheck.h"
#include "Setup/OldInstalls.h"
#include "Setup/ProgramRecord.h"
#include "Setup/Setup.h"
#include "Setup/SourceFiles1989.h"

#include "mechwarrior/problem.h"

#include <rekit/family_root.h>
#include <rekit/files.h>
#include <rekit/game_folder.h>
#include <rekit/game_location.h>
#include <rekit/old_install.h>
#include <rekit/sdl/game_menu.h>
#include <rekit/sdl/pickers.h>
#include <rekit/sdl/setup_screen.h>
#include <rekit/sdl/setup_serve.h>
#include <rekit/sdl/update.h>
#include <rekit/shared_original.h>
#include <rekit/sources.h>
#include <rekit/status.h>

#include <SDL3/SDL.h>

#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cctype>
#include <cstring>
#include <exception>
#include <filesystem>
#include <iterator>
#include <string>
#include <vector>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#ifndef MECHWARRIOR_VERSION
#define MECHWARRIOR_VERSION "dev"
#endif
#ifndef MECHWARRIOR_SETUP_APPID
#error MECHWARRIOR_SETUP_APPID comes from CMakeLists.txt: the AppId of the Setup, read from tools/package/installer.iss
#endif

namespace setup = mw1o::setup;

namespace {

// A path from UTF-8 (fs::u8path is deprecated in C++20).
std::filesystem::path utf8_path(const std::string& s) { return std::filesystem::path(std::u8string(s.begin(), s.end())); }
std::string utf8_string(const std::filesystem::path& p) {
  const std::u8string s = p.u8string();
  return std::string(s.begin(), s.end());
}

std::string game_install(const std::string& user);

std::string program_dir() {
  const char* base = SDL_GetBasePath();
  return base ? base : "";
}

// No player at this run: a hidden or scripted one (MW1O_HIDDEN, an offscreen or dummy video driver). No picker,
// message box or window that takes focus ever opens then.
bool unattended() {
  if (std::getenv("MW1O_HIDDEN")) return true;
  const char* driver = std::getenv("SDL_VIDEO_DRIVER");
  return driver && (!std::strcmp(driver, "offscreen") || !std::strcmp(driver, "dummy"));
}

std::string json_text(const std::string& s) {
  std::string o;
  for (char c : s) {
    if (c == '"' || c == '\\') o += '\\', o += c;
    else if (static_cast<unsigned char>(c) < 0x20) {
      char b[8];
      std::snprintf(b, sizeof(b), "\\u%04x", static_cast<unsigned char>(c));
      o += b;
    } else o += c;
  }
  return o;
}

void say_error(bool setupOnly, const std::string& why) {
  std::fprintf(stderr, "setup: %s\n", why.c_str());
  if (setupOnly) std::printf("{\"error\": \"%s\"}\n", json_text(why).c_str()), std::fflush(stdout);
  else MwNoteProblem(why.c_str());  // the start's message (SDLMain)
}

// A file check's one line, on stdout (and in the log); on stderr when stdout carries the launcher's answer. "" nothing
// was amiss; else what the player is told.
std::string say_files(const setup::FilesReport& r, std::FILE* to = stdout) {
  std::fprintf(to, "setup: %s\n", setup::files_log(r).c_str());
  std::fflush(to);
  return setup::files_note(r);
}

// The words for a find: which BTECH.EXE it holds, and what is amiss with its files.
std::string describe(const rekit::Found& f, bool imported, std::FILE* log) {
  const std::string which = setup::edition(f.version);
  const std::string what = which == "1989" ? " (the 1989 release)" : which.empty() ? "" : " (the " + which + " revision)";
  const setup::FilesReport report = setup::check_found(f, imported);
  say_files(report, log);
  if (const std::string files = setup::files_pick_note(report); !files.empty())
    return std::string(setup::kTitle) + (which.empty() ? "" : " (" + which + ")") + ". " + files;
  return std::string(f.on_disk ? "An installed copy of " : "A download of ") + setup::kTitle + what + ".";
}

// MW1 on the kit's screens: its title and the rebuild's badge (data/setup). The look is the kit's, the same in every
// game (re-kit one_look). Nothing in it is the original game's.
rekit::sdl::Theme theme() {
  rekit::sdl::Theme t;
  const std::filesystem::path setup = std::filesystem::path(MwSdlDataDirectory()) / "setup";
  t.header = "MECHWARRIOR 1";
  t.badge = (setup / "badge.png").string();
  return t;
}

// MW1's recipe for the kit's setup, on its screen or on the launcher's (`served`: stdout is the launcher's then).
// `in_use`: the game folder in use, "" none.
rekit::sdl::Game kit_game(const std::string& user, const std::string& in_use, bool served) {
  rekit::sdl::Game g;
  g.id = setup::kId, g.title = setup::kTitle, g.folder_key = setup::kFolderKey, g.folder_name = setup::kFolderName;
  g.program = "BTECH.EXE";
  g.rules = setup::rules(), g.hints = setup::hints();
  // A fresh setup searches this computer first and offers the catalog's download only when it finds no copy.
  g.original_catalogs.assign(std::begin(setup::kOriginalCatalogs), std::end(setup::kOriginalCatalogs));
  g.catalog_keys = {setup::kCatalogKey}, g.original_key = setup::kOriginalKey;
  g.version = setup::build_tag();
  // The files the catalog's 1989 download unpacks to, as the install keeps them (SourceFiles1989.h): another family
  // game's install made from that download is copied, each file checked, before it is downloaded again. The list is
  // the program's own; if it ever didn't read, nothing would be copied and the download would be offered as before.
  if (std::string why; !rekit::parse_source_files(kMw1989SourceFiles, &g.source_files, &why))
    std::fprintf(stderr, "setup: the 1989 download's list of files does not read: %s\n", why.c_str());
  const std::string pdir = program_dir();
  const bool imported = setup::story_imported(user);
  g.search = [user, pdir, in_use, imported, served] {
    bool s = false;
    if (in_use.empty()) {
      const std::string found = setup::find_install("", user, pdir, &s, game_install(user));
      return found.empty() ? setup::find_download() : found;
    }
    // Choosing again: another copy than the one in use, or the player's own. But for the launcher a ready one of the
    // player's own is the answer while the one in use can't be played: its look finds that in place, and it is used.
    const std::string own = game_install(user);
    if (served && setup::check_install(in_use, imported).state != rekit::Status::kReady &&
        setup::check_install(own, imported).state == rekit::Status::kReady)
      return own;
    return setup::find_other_install({in_use, own}, user, pdir);
  };
  std::FILE* const log = served ? stderr : stdout;
  g.describe = [imported, log](const rekit::Found& f) { return describe(f, imported, log); };
  // A copy found on this computer is shown first, with describe's words, when its edition is unknown or its files
  // aren't all the known ones; else it is installed at once.
  g.asks_first = [imported](const rekit::Found& f) {
    return setup::edition(f.version).empty() || !setup::files_pick_note(setup::check_found(f, imported)).empty();
  };
  g.recognise = setup::recognise;
  g.install = [imported](const rekit::Found& f, const std::string& out, const std::string&, const rekit::sdl::ProgressFn& progress) {
    const setup::Installed r = setup::install(f, out, [&](double at, const std::string& file) {
      return progress(rekit::sdl::Progress{"Copying the game files", at, file});
    });
    rekit::sdl::InstallResult o;
    o.ok = r.ok, o.cancelled = r.cancelled, o.install_dir = r.dir;
    o.summary = r.ok ? std::string(setup::kTitle) + " is set up: " + std::to_string(r.files) + " files copied into " + r.dir + "."
                : r.cancelled ? "Stopped. Nothing was changed."
                              : "Nothing was copied: " + r.error;
    if (r.ok)
      if (const std::string files = setup::files_note(setup::check_folder(r.dir, imported)); !files.empty()) o.summary += " " + files;
    return o;
  };
  return g;
}

// The kit's screen: the find offered or looked for, copied in, the game's folder (or "").
std::string run_screen(bool setupOnly, const std::string& found, bool searched, const std::string& user, int* exit) {
  const rekit::sdl::Game g = kit_game(user, searched ? std::string() : found, false);
  rekit::sdl::SetupOptions o;
  o.hidden = unattended();
  o.user_folder = user, o.default_out = game_install(user), o.program_dir = program_dir();
  // Found by the search. A first start (no game folder chosen yet) leaves it to the kit's own first-start search, which
  // sets that copy up at once; after a chosen folder went missing it is offered, to copy in or pass over.
  if (searched) {
    if (mwSdlGameFolder[0]) o.look_first = found;
  } else if (!found.empty()) {
    o.in_use = found, o.play_button = !setupOnly && setup::check_install(found, setup::story_imported(user)).state == rekit::Status::kReady;
    const std::string files = say_files(setup::check_folder(found, setup::story_imported(user)));
    if (!files.empty()) o.notice = "The files in use: " + files;
    o.same_words = "Those are the files in use. Pick another copy.";
  }
  const rekit::sdl::SetupResult r = rekit::sdl::run_setup(g, theme(), o);
  *exit = r.exit;
  if (r.exit == rekit::kSetupFailed) say_error(setupOnly, r.error);
  return r.exit == rekit::kSetupReady ? r.install_dir : std::string();
}

// What the player picked, walked by the kit and copied into the game's folder's install/ (the player's folder's when
// there is none). "" with `why` when not.
std::string take_copy(const std::string& picked, const std::string& user, std::string* why) {
  const rekit::Found f = rekit::find_source(picked, setup::rules());
  std::printf("setup: looked at %s: %s\n", picked.c_str(), f.kind == rekit::Found::kNothing ? "nothing" : setup::edition(f.version).c_str());
  if (!f.detail.empty()) std::fprintf(stderr, "%s", f.detail.c_str());
  if (f.kind != rekit::Found::kInstall) {
    *why = setup::recognise(picked);
    if (why->empty()) *why = "No copy of " + std::string(setup::kTitle) + " this program knows was found in " + picked + ".";
    return "";
  }
  const std::string files = say_files(setup::check_found(f, setup::story_imported(user)));
  if (!files.empty()) std::fprintf(stderr, "setup: %s\n", files.c_str());
  const setup::Installed r = setup::install(f, game_install(user));
  if (!r.ok) {
    *why = r.error;
    return "";
  }
  std::printf("setup: copied %d files into %s\n", r.files, r.dir.c_str());
  return r.dir;
}

// What is wrong with a served ask's arguments, else "". The kit passes over arguments it doesn't know, and would
// install into the default folder for a --folder without its folder.
std::string wrong_ask(const std::vector<std::string>& args) {
  const std::string& ask = args[0];
  const std::size_t n = args.size();
  if (ask == "--shared")
    return n == 1 || (n == 3 && args[1] == "--folder" && !args[2].empty()) ? ""
                                                                          : "--setup --shared takes --folder and a folder, or nothing.";
  // Any other verb (the kit's --copies, --add and --first-run among them: their hooks aren't set) is answered as the
  // kit answers a game without the hook, before anything of a start is done.
  if (ask != "--describe" && ask != "--search" && ask != "--look" && ask != "--install") return "not a setup this game answers";
  if (ask == "--describe" || ask == "--search") return n == 1 ? "" : "--setup " + ask + " takes nothing after it.";
  if (n < 2 || args[1].empty()) return "--setup " + ask + " needs the pick.";
  if (ask == "--look") return n == 2 ? "" : "--setup --look takes the pick and nothing after it.";
  if (n == 2 || (n == 4 && args[2] == "--folder" && !args[3].empty())) return "";
  return "--setup --install takes the pick, then --folder and a folder or nothing.";
}

// A test's hook without the test's own player's folder: why a served ask is refused, else "".
std::string hook_without_folder() {
  if (const char* own = std::getenv("MECHWARRIOR_SAVE_DIRECTORY"); own && *own) return "";
  for (const char* hook : {"MECHWARRIOR_SETUP_PICK", "REKIT_SETUP_GO"})
    if (const char* v = std::getenv(hook); v && *v)
      return std::string(hook) + " is a test's, so it needs MECHWARRIOR_SAVE_DIRECTORY to name the test's own folder. Nothing was done.";
  return "";
}

// A served ask that isn't answered: its last line and exit.
int refuse_ask(const std::string& why) {
  rekit::SetupMessage m;
  m.done = true, m.summary = why;
  std::printf("%s\n", rekit::setup_message_json(m).c_str());
  std::fflush(stdout);
  std::fprintf(stderr, "setup: %s\n", why.c_str());
  return rekit::kSetupFailed;
}

// stderr of a served look or install, into setup.log in the player's folder, anew each time: the launcher shows
// nobody what is said there. Left where it is when the file can't be written.
void open_served_log(const std::string& user) {
  std::error_code ec;
  std::filesystem::create_directories(user, ec);
  const std::string path = (std::filesystem::path(user) / "setup.log").string();
  std::FILE* can = std::fopen(path.c_str(), "w");  // freopen closes a stream it can't open: see first that it can
  if (!can) return;
  std::fclose(can);
  if (std::freopen(path.c_str(), "w", stderr)) std::setvbuf(stderr, nullptr, _IONBF, 0);
}

#if defined(_WIN32)
// Inno Setup's record of an install (tools/package/installer.iss: its AppId, the release's or a test build's stand-in,
// CMakeLists.txt) in `root` (this user's registry or the machine's), naming `folder`.
bool setup_record_names(HKEY root, const std::filesystem::path& folder) {
  HKEY key;
  if (RegOpenKeyExW(root, L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{" MECHWARRIOR_SETUP_APPID "}_is1", 0,
                    KEY_READ | KEY_WOW64_64KEY, &key) != ERROR_SUCCESS)
    return false;
  wchar_t value[4096] = {};
  DWORD size = sizeof(value) - sizeof(wchar_t), type = 0;
  const bool read = RegQueryValueExW(key, L"InstallLocation", nullptr, &type, reinterpret_cast<BYTE*>(value), &size) == ERROR_SUCCESS &&
                    type == REG_SZ;
  RegCloseKey(key);
  std::error_code ec;
  return read && std::filesystem::equivalent(std::filesystem::path(value), folder, ec);
}
#endif

// How this program was installed, for the menu's UPDATES (rekit/update.h): a build that is no release is never
// updated; a Mac app; Inno Setup's install (its uninstaller beside the program), for this user or every user; an
// AppImage; else the folder a zip or tarball was unpacked into.
rekit::InstallKind install_kind() {
  using K = rekit::InstallKind;
  if (!*setup::build_tag()) return K::kDevelopment;
  const std::string self = setup::self_path();
  if (self.empty()) return K::kUnknown;
  const std::filesystem::path dir = utf8_path(self).parent_path();
  std::error_code ec;
  // A release-tagged build still in its build tree is no install.
  if (std::filesystem::is_regular_file(dir / "CMakeCache.txt", ec) || std::filesystem::is_regular_file(dir.parent_path() / "CMakeCache.txt", ec))
    return K::kDevelopment;
#if defined(__APPLE__)
  const std::filesystem::path contents = dir.parent_path();
  return dir.filename() == "MacOS" && contents.filename() == "Contents" && contents.parent_path().extension() == ".app" ? K::kMacApp
                                                                                                                      : K::kUnknown;
#elif defined(_WIN32)
  if (!std::filesystem::exists(dir / "unins000.exe", ec)) return K::kFolder;
  if (setup_record_names(HKEY_CURRENT_USER, dir)) return K::kWindowsSetupUser;
  return setup_record_names(HKEY_LOCAL_MACHINE, dir) ? K::kWindowsSetupMachine : K::kUnknown;
#else
  const char *appimage = std::getenv("APPIMAGE"), *appdir = std::getenv("APPDIR");
  if (appimage && appdir && setup::started_file(self, appimage, appdir) == appimage) return K::kAppImage;
  return K::kFolder;
#endif
}

// The release's file an install of this kind updates from (tools/build_package.py names them; the kit's DESIGN.md,
// Release file names): Mech1-v<X.Y.Z>-<platform>, Mech1-Setup-v<X.Y.Z>.exe. The signed catalog's "files" win over these.
std::string release_file(rekit::InstallKind kind) {
  using K = rekit::InstallKind;
  switch (kind) {
    case K::kWindowsSetupUser:
    case K::kWindowsSetupMachine: return "Mech1-Setup-v{version}.exe";
    case K::kMacApp: return "Mech1-v{version}-mac.dmg";
    case K::kAppImage: return "Mech1-v{version}-x86_64.AppImage";
#if defined(_WIN32)
    case K::kFolder: return "Mech1-v{version}-win64.zip";
#else
    case K::kFolder: return "Mech1-v{version}-linux-x86_64.tar.gz";
#endif
    default: return "";
  }
}

// The game's folder L (rekit::game_location, the kit's DESIGN.md "Where a game lives"): a Setup's folder, a zip's or
// tarball's folder holding only the package's files, an AppImage's folder in the family folder, the dmg's folder
// wherever it was put. "" when there is none (a build that is no release, a folder holding other files, one this
// user can't write): the player's folder's install/ is used then. Asked once a run; why is logged.
std::string game_folder() {
  static bool asked = false;
  static std::string folder;
  if (asked) return folder;
  asked = true;
  const rekit::InstallKind kind = install_kind();
  const std::string self = setup::self_path();
  const char* appimage = std::getenv("APPIMAGE");
  std::string program = self;  // a Mac app: any path inside the .app
  if (kind == rekit::InstallKind::kAppImage && appimage && *appimage) program = appimage;
  else if (kind != rekit::InstallKind::kMacApp && !self.empty()) program = utf8_string(utf8_path(self).parent_path());  // its folder
  const rekit::GameLocation l = rekit::game_location(program, setup::kFolderKey, setup::kFolderName, kind,
                                                     kind == rekit::InstallKind::kWindowsSetupMachine);
  folder = l.folder;
  std::fprintf(stderr, "setup: the game's folder: %s (%s)\n", folder.empty() ? "none" : folder.c_str(), l.why.c_str());
  return folder;
}

// Where the setup puts the original's files: the game's folder's install/, else the player's folder's
// (setup::default_install). An AppImage's folder in the family folder is the one place not judged by what it holds:
// one by that name holding other things and not marked as this game's is never filled.
std::string game_install(const std::string& user) {
  const std::string folder = game_folder();
  if (folder.empty()) return setup::default_install(user);
  std::error_code ec;
  const std::filesystem::path l = utf8_path(folder);
  if (install_kind() == rekit::InstallKind::kAppImage && std::filesystem::exists(l, ec) && !std::filesystem::is_empty(l, ec) &&
      !std::filesystem::exists(l / rekit::kGameFolderMark, ec)) {
    static bool said = false;
    if (!said) std::fprintf(stderr, "setup: %s holds other things and is not this game's: the player's folder is used\n", folder.c_str());
    said = true;
    return setup::default_install(user);
  }
  return (folder.back() == '/' || folder.back() == '\\' ? folder : folder + "/") + "install";
}

// The game's folder made this game's once the original's files are set up in its install/: its mark (the kit judges
// the folder and writes it), and the family folder recorded when the game's folder already sits in one
// (rekit::may_record_run). Nothing for a copy anywhere else.
void settle_game_folder(const std::string& install) {
  const std::string folder = game_folder();
  std::error_code ec;
  if (folder.empty() || install.empty() || !std::filesystem::exists(utf8_path(install), ec) ||
      !std::filesystem::equivalent(utf8_path(install), utf8_path(folder) / "install", ec))
    return;
  std::string error;
  // The kit judges the folder: what stays with a game, the package's files (rebuild-files.sha256) or, without them,
  // the running program's own package (the dmg's app), and the kit's own.
  if (!rekit::mark_game_folder(folder, setup::kFolderKey, rekit::sdl::UpdateSource().stay, &error))
    std::fprintf(stderr, "setup: %s is not marked as the game's folder: %s\n", folder.c_str(), error.c_str());
  const bool all_users = install_kind() == rekit::InstallKind::kWindowsSetupMachine;
  if (rekit::may_record_run(folder, all_users) &&
      !rekit::write_family_root({utf8_string(utf8_path(folder).parent_path()), all_users ? "all" : "user", setup::kFolderKey, ""}, &error))
    std::fprintf(stderr, "setup: couldn't record the family folder: %s\n", error.c_str());
}

// Every copy so far was set up in the player's folder's install/. On the first start that has a game folder, that copy
// moves once into the game folder's install/ (the kit's DESIGN.md, Existing installs): only one this setup made (its
// mechwarrior-install.txt), never a player's own copy, and only while it is the one in use (MechWarrior.ini names it,
// or nothing does). On the same disk a rename; across disks a copy (its room checked first), then the old one
// removed; never half moved. game_folder is pointed at the new place and the game's folder marked. A copy that can't
// move is read where it is. It runs after the player's folder itself was settled (MwSetupSettleUserFolder: an
// earlier MicroProse or preview folder, game_folder rewritten), so `remembered` names this folder's install/.
// Returns the folder it is in now ("" when nothing was moved).
std::string move_old_install(const std::string& user, const std::string& remembered) {
  namespace fs = std::filesystem;
  const std::string from = setup::default_install(user), to = game_install(user);
  std::error_code ec;
  const fs::path old_dir = utf8_path(from), new_dir = utf8_path(to);
  if (from.empty() || to.empty() || fs::equivalent(old_dir, new_dir, ec) || !fs::is_regular_file(old_dir / setup::kInstallMarker, ec))
    return "";
  if (!remembered.empty() && !fs::equivalent(utf8_path(remembered), old_dir, ec)) return "";  // another copy is in use
  if (fs::exists(new_dir, ec) && !fs::is_empty(new_dir, ec)) {
    std::fprintf(stderr, "setup: the game files stay in %s: %s is already there\n", from.c_str(), to.c_str());
    return "";
  }
  fs::remove(new_dir, ec);  // an empty one
  fs::create_directories(new_dir.parent_path(), ec);
  ec.clear();
  fs::rename(old_dir, new_dir, ec);
  if (ec) {  // another disk
    const rekit::CopyResult c = rekit::copy_folder(from, to);
    if (!c.ok) {
      std::error_code gone;
      fs::remove_all(new_dir, gone);  // never half moved: it was empty or not there before
      std::fprintf(stderr, "setup: the game files are read where they are, %s: %s\n", from.c_str(),
                   c.no_space ? "not enough room to move them" : c.error.c_str());
      return "";
    }
    fs::remove_all(old_dir, ec);
    if (ec) std::fprintf(stderr, "setup: %s could not be removed after the move (%s)\n", from.c_str(), ec.message().c_str());
  }
  std::fprintf(stderr, "setup: moved the game files from %s into %s\n", from.c_str(), to.c_str());
  settle_game_folder(to);
  return to;
}

// The start's words for the corner (rekit::sdl::MenuHooks::start_note): an earlier Setup's folder cleared or left.
std::string& start_note() {
  static std::string note;
  return note;
}

// Earlier Setups' folders no uninstaller points to (re-kit's old_install.h): cleared of the files a Setup put there,
// once, at a start that plays, after the player's folder and the game files settled (MwSetupSettleUserFolder,
// move_old_install), so their install/ and saves have been taken first. Not in a run that names its own save folder
// (MECHWARRIOR_SAVE_DIRECTORY: a test's or a sandbox's) or under any check (RE_KIT_TEST), never the machine's folders,
// unless it names the folders to look at too (MECHWARRIOR_OLD_INSTALL_FOLDERS, ';' between them: checks' twins). The
// release's AppId is always left with this build's (a test build's stand-in).
void clear_old_installs(const std::string& user) {
  static bool done = false;
  if (done) return;
  done = true;
  std::vector<std::string> folders;
  if (const char* list = std::getenv("MECHWARRIOR_OLD_INSTALL_FOLDERS"); list && *list) {
    std::string all = list;
    for (size_t at = 0; at <= all.size();) {
      const size_t end = std::min(all.find(';', at), all.size());
      if (end > at) folders.push_back(all.substr(at, end - at));
      at = end + 1;
    }
  } else if (std::getenv("MECHWARRIOR_SAVE_DIRECTORY") || std::getenv("RE_KIT_TEST")) {
    std::fprintf(stderr, "setup: old installs: none looked at (%s names no folders)\n",
                 std::getenv("RE_KIT_TEST") ? "a check" : "a run with its own save folder");
    return;
  }
  const rekit::OldInstallGame g =
      setup::old_install_game(setup::old_install_app_ids(MECHWARRIOR_SETUP_APPID, MECHWARRIOR_RELEASE_APPID), user, folders);
  const std::vector<rekit::OldInstall> results = rekit::clear_old_installs(g, program_dir());
  for (const rekit::OldInstall& r : results) std::fprintf(stderr, "setup: %s\n", rekit::old_install_log(r, setup::kFolderName).c_str());
  start_note() = rekit::old_install_note(user, results, setup::kFolderName);
}

// What the menu says and does for MW1 (SDLMenu.h), for the game folder in use.
rekit::sdl::MenuHooks menu_hooks(const std::string& game) {
  namespace fs = std::filesystem;
  rekit::sdl::MenuHooks h;
  const std::string user = setup::user_folder();  // MECHWARRIOR_SAVE_DIRECTORY when the run names one
  const bool imported = setup::story_imported(user);
  h.title = setup::kTitle;
  h.version = MECHWARRIOR_VERSION;
  h.user_folder = user;
  h.log_file = MwSdlLogPath();
  h.files_in_use = game;
  h.report_url = "https://github.com/telltaleatheist/mech1-re/issues";
  h.install = install_kind();
  // The program's folder: on the Mac the app's Contents/Resources, where the package's record is (the signature
  // seals the rest); an AppImage's usr/bin.
  h.program_dir = program_dir();
  h.start_note = start_note();
  h.leave_out = setup::leave_out();
  // A copy installed before the kit kept records: the program's own check of the files it knows.
  h.check_game_files = [game, imported] {
    std::vector<std::string> problems;
    if (const std::string note = setup::files_note(setup::check_folder(game, imported)); !note.empty()) problems.push_back(note);
    return problems;
  };
  const std::string settings = MwSdlUserConfigurationPath();
  if (!settings.empty()) h.settings = {settings};
  h.reset_settings = [] { return MwSdlResetUserConfiguration(); };
  // UPDATES: the Rebuild's releases (mw1r-vX.Y.Z on mech1-re), found through the launcher's signed catalog; before an
  // update the saves, the story and the settings are copied to Backups. A build that is no release has no version to
  // compare: no check at all (an empty repo).
  if (!*setup::build_tag()) return h;
  rekit::sdl::UpdateSource& u = h.update;
  u.recipe = {setup::kOriginalKey, "mech1-re", "mw1r-v", setup::build_tag(), release_file(h.install), h.install};
  u.game_name = setup::kFolderName;                // a Setup copy in an old default moves into <family root>\<this>
  u.old_defaults = {"MechWarrior 1 Rebuild"};      // every earlier Setup's {autopf}\MechWarrior 1 Rebuild
  u.catalogs.assign(std::begin(setup::kOriginalCatalogs), std::end(setup::kOriginalCatalogs));
  u.keys = {setup::kCatalogKey};
  u.keep_now = [user, settings] { return MwSetupBackupList(user, settings); };  // at backup time: today's saves too
  // The install and update counts (the kit's docs/counts.md; README, Privacy): the signed catalog's address when the
  // start's check read one, else the site's; send_counts=0 in MechWarrior.ini sends none.
  u.counts_url = "https://reverse-engineered.com/launcher/hit";
  u.counts_on = [] { return mwSdlSendCounts; };
  return h;
}

}  // namespace

MwSdlMenuRecipe MwSetupMenuRecipe(void) { return MwSdlMenuRecipe{menu_hooks, theme}; }

rekit::sdl::Game MwSetupKitGame(const std::string& user) { return kit_game(user, "", false); }

std::vector<std::string> MwSetupBackupList(const std::string& user, const std::string& settings) {
  namespace fs = std::filesystem;
  std::vector<std::string> keep;
  std::error_code ec;
  for (fs::directory_iterator it(user, ec), end; !ec && it != end; it.increment(ec)) {
    std::string ext = it->path().extension().string();
    for (char& c : ext) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    if (ext == ".GAM" && it->is_regular_file(ec)) keep.push_back(it->path().string());
  }
  keep.push_back((fs::path(user) / "story").string());
  if (!settings.empty()) keep.push_back(settings);
  return keep;
}

bool MwSetupUnattended(void) { return unattended(); }

int MwSetupPrintStatus(void) {
  // Anything else printed while answering goes to stderr: stdout carries the one JSON line.
  std::fflush(stdout);
  const std::string user = setup::user_folder();
  rekit::Status st = setup::status(setup::remembered_folder(user), user, program_dir(), MECHWARRIOR_VERSION);
  // The files, for a copy that is ready and has nothing else to be said of it.
  if (st.state == rekit::Status::kReady && st.note.empty())
    st.note = setup::files_status_note(setup::check_folder(st.where, setup::story_imported(user)));
  st.setup = rekit::sdl::served_setup(kit_game(user, "", false));  // MwSetupServe answers the launcher, --shared too
  std::printf("%s\n", rekit::status_json(st).c_str());
  std::fflush(stdout);
  return 0;
}

void MwSetupSettleUserFolder(void) {
  // The original's saves in the copy in use and in the setup's old copy beside the saves, brought across before any
  // setup of this start can replace either (docs/upgrade-audit.md, gap 1).
  struct Import {
    ~Import() {
      const std::string user = setup::user_folder();
      if (user.empty()) return;
      const std::string remembered = setup::remembered_folder(user), old = setup::default_install(user);
      if (!remembered.empty()) MwSetupImportDosSaves(remembered.c_str());
      std::error_code ec;
      if (!old.empty() && (remembered.empty() || !std::filesystem::equivalent(remembered, old, ec)))
        MwSetupImportDosSaves(old.c_str());
    }
  } import;
  if (std::getenv("MECHWARRIOR_SAVE_DIRECTORY")) return;  // a folder named by the run: nothing to settle
  const setup::Settled s =
      setup::settle_user_folder(setup::pref_folder(rekit::family().folder, setup::kApplication),
                                setup::pref_folder(setup::kOldOrganisation, setup::kOldApplication));
  if (s.kind == setup::Settled::kMoved)
    std::fprintf(stderr, "setup: moved %s to %s\n", s.from.c_str(), s.folder.c_str());
  else if (s.kind == setup::Settled::kMoveFailed)
    std::fprintf(stderr, "setup: %s; this start uses %s, the move is tried again at the next\n", s.error.c_str(),
                 s.folder.c_str());
  else if (s.kind == setup::Settled::kCarried)
    std::fprintf(stderr, "setup: copied %d files once from %s (left as it was)\n", s.files, s.from.c_str());
  if (!s.error.empty() && s.kind != setup::Settled::kMoveFailed) std::fprintf(stderr, "setup: %s\n", s.error.c_str());
}

void MwSetupImportDosSaves(const char* game) {
  const std::string user = setup::user_folder();
  for (const setup::ImportedSave& s : setup::import_dos_saves(game ? game : "", user)) {
    if (s.kind == setup::ImportedSave::kCopied)
      std::fprintf(stderr, "setup: the original's save %s copied from %s into %s (left there as it was)\n", s.name.c_str(),
                   game, user.c_str());
    else if (s.kind == setup::ImportedSave::kSame)
      std::fprintf(stderr, "setup: the original's save %s is already in %s\n", s.name.c_str(), user.c_str());
    else if (s.kind == setup::ImportedSave::kKeptYours)
      std::fprintf(stderr, "setup: a different save named %s is already in %s and is kept; the original's stays in %s\n",
                   s.name.c_str(), user.c_str(), game);
    else
      std::fprintf(stderr, "setup: the original's save %s could not be copied from %s (%s); tried again at the next start\n",
                   s.name.c_str(), game, s.why.c_str());
  }
}

void MwSetupRecordProgram(void) {
  const char *appimage = std::getenv("APPIMAGE"), *appdir = std::getenv("APPDIR");
  setup::ProgramStart s;
  s.hidden = unattended(), s.tag = setup::build_tag(), s.self = setup::self_path();
  s.appimage = appimage ? appimage : "", s.appdir = appdir ? appdir : "";
  s.user = setup::user_folder();
  setup::record_program(s);
}

bool MwSetupMoveLooseMacApp(void) {
  if (install_kind() != rekit::InstallKind::kMacApp) return false;
  return rekit::sdl::move_loose_mac_app_at_start(setup::kFolderKey, setup::kFolderName,
                                                 [](const std::string& line) { std::fprintf(stderr, "setup: %s\n", line.c_str()); });
}

bool MwSetupMovesLooseApp(int argc, bool unattended, bool scripted) { return argc == 1 && !unattended && !scripted; }

bool MwSetupServedAsk(int count, char** words) {
  return rekit::sdl::serves_setup(std::vector<std::string>(words, words + count));
}

int MwSetupServe(int count, char** words) {
  const std::vector<std::string> args(words, words + count);
#if !defined(_WIN32)
  std::signal(SIGPIPE, SIG_IGN);  // a launcher that has gone: the work goes on
#endif
  if (const std::string why = wrong_ask(args); !why.empty()) return refuse_ask(why);
  if (const std::string why = hook_without_folder(); !why.empty()) return refuse_ask(why);
  MwSetupSettleUserFolder();
  const std::string user = setup::user_folder();
  if (user.empty()) return refuse_ask("There is no folder for the player's files.");
  try {
    if (args[0] == "--look" || args[0] == "--install" || args[0] == "--shared") open_served_log(user);
    const std::string remembered = setup::remembered_folder(user);
    std::string in_use;
    if (args[0] == "--search") {
      bool searched = false;
      in_use = setup::find_install(remembered, user, program_dir(), &searched, game_install(user));
      if (searched) in_use.clear();
    }
    rekit::sdl::SetupOptions o;
    o.hidden = true, o.user_folder = user, o.default_out = game_install(user), o.program_dir = program_dir();
    const rekit::sdl::SetupResult r = rekit::sdl::serve_setup(kit_game(user, in_use, true), o, args);
    settle_game_folder(r.install_dir);
    if (!r.install_dir.empty() && remembered != r.install_dir) {
      MwSdlLoadUserConfiguration();  // names the file; what it holds isn't used here
      MwSdlSaveUserText("game_folder", r.install_dir.c_str());
      if (setup::remembered_folder(user) != r.install_dir)
        std::fprintf(stderr, "setup: couldn't save the game folder in MechWarrior.ini\n");
    }
    return r.exit;
  } catch (const std::exception& e) {
    return refuse_ask(std::string("The setup failed: ") + e.what());
  }
}

int MwSetupResolveGame(MwSetupMode mode, char* folder, size_t size) {
  rekit::sdl::unattended() = [] { return unattended(); };
  const bool setupOnly = mode == MW_SETUP_ONLY;  // its errors go to the launcher as JSON; no PLAY on the screen
  const std::string user = setup::user_folder();
  if (const std::string moved = move_old_install(user, mwSdlGameFolder); !moved.empty() && mwSdlGameFolder[0]) {
    if (moved.size() < sizeof(mwSdlGameFolder)) {
      std::strcpy(mwSdlGameFolder, moved.c_str());
      MwSdlSaveUserText("game_folder", mwSdlGameFolder);
    } else {  // the next start still finds it, as the game's folder's install/
      std::fprintf(stderr, "setup: game_folder not updated: path too long (%s)\n", moved.c_str());
    }
  }
  if (!setupOnly) clear_old_installs(user);
  std::string game;
  bool searched = false;
  const std::string found = setup::find_install(mwSdlGameFolder, user, program_dir(), &searched, game_install(user));
  // A copy with files missing is never played: the setup opens on it (its PLAY hidden); a hidden run fails, saying why.
  if (mode == MW_SETUP_PLAY && !found.empty() && !searched &&
      setup::check_install(found, setup::story_imported(user)).state == rekit::Status::kReady)
    game = found;
  // A test's stand-in for the player's pick: walked and copied in with no screen.
  if (const char* scripted = std::getenv("MECHWARRIOR_SETUP_PICK"); game.empty() && scripted) {
    std::string why;
    game = take_copy(scripted, user, &why);
    if (game.empty()) return say_error(setupOnly, why), rekit::kSetupFailed;
  }
  // A check's hidden screen (REKIT_SETUP_FRAMES, the kit's hooks driving it; still no picker), else none unattended.
  const bool checked = std::getenv("REKIT_SETUP_FRAMES") != nullptr;
  if (game.empty() && unattended() && !checked) {
    std::string why = "No copy of " + std::string(setup::kTitle) + " is set up, and no player is at this run.";
    if (!found.empty() && !searched) {
      const setup::Check c = setup::check_install(found, setup::story_imported(user));
      if (c.state == rekit::Status::kIncomplete) {
        why = "The copy in " + found + " can't be played:";
        for (const std::string& m : c.missing) why += " " + m + ";";
        why.back() = '.';
        why += " No player is at this run to pick another.";
      }
    }
    say_error(setupOnly, why);
    return setupOnly ? rekit::kSetupFailed : rekit::kSetupCancelled;
  }
  if (game.empty()) {  // a player is here (or a check): the kit's setup screen
    int exit = rekit::kSetupCancelled;
    game = run_screen(setupOnly, found, searched, user, &exit);
    if (game.empty()) {
      if (exit == rekit::kSetupCancelled) std::printf("setup: cancelled\n");
      return exit;
    }
  }
  if (game.size() >= size) return rekit::kSetupFailed;
  std::strcpy(folder, game.c_str());
  if (std::strcmp(folder, mwSdlGameFolder)) {
    settle_game_folder(game);
    std::error_code ec;  // set up in the game's folder, the player's folder may not be there yet
    std::filesystem::create_directories(utf8_path(user), ec);
    MwSdlSaveUserText("game_folder", folder);
  }
  std::printf("setup: game files %s\n", folder);
  std::fflush(stdout);
  return rekit::kSetupReady;
}
