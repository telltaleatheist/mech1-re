#include <rekit/family.h>
#include "Setup/OldInstalls.h"

#include <filesystem>
#include <set>

#include <rekit/family_root.h>

#include "Setup/KnownFiles.h"  // generated from tools/package/known-files.txt: kKnownFilesTable

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <knownfolders.h>
#include <shlobj.h>
#endif

namespace mw1o::setup {

std::vector<std::string> old_install_folders(const std::vector<std::string>& bases, const std::string& family_root) {
  namespace fs = std::filesystem;
  std::vector<std::string> out;
  std::set<std::string> seen;
  auto add = [&](const fs::path& p) {
    const std::string s = p.lexically_normal().string();
    if (seen.insert(s).second) out.push_back(s);
  };
  for (const std::string& b : bases) {
    if (b.empty()) continue;
    add(fs::path(b) / kOldDefaultFolder);
    add(fs::path(b) / rekit::family().folder / kOldDefaultFolder);
  }
  if (!family_root.empty()) add(fs::path(family_root) / kOldDefaultFolder);
  return out;
}

std::vector<std::string> program_files_bases() {
  std::vector<std::string> out;
#if defined(_WIN32)
  for (REFKNOWNFOLDERID id : {FOLDERID_ProgramFiles, FOLDERID_ProgramFilesX86, FOLDERID_UserProgramFiles}) {
    PWSTR w = nullptr;
    if (SHGetKnownFolderPath(id, KF_FLAG_DONT_VERIFY, nullptr, &w) == S_OK && w) {
      const int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
      if (n > 1) {
        std::string s(static_cast<size_t>(n - 1), '\0');
        WideCharToMultiByte(CP_UTF8, 0, w, -1, s.data(), n, nullptr, nullptr);
        out.push_back(s);
      }
    }
    CoTaskMemFree(w);
  }
#endif
  return out;
}

const std::vector<rekit::ManifestEntry>& known_files(std::string* why) {
  static std::string error;
  static const std::vector<rekit::ManifestEntry> table = [] {
    std::vector<rekit::ManifestEntry> t;
    if (!rekit::parse_known_files(kKnownFilesTable, &t, &error)) t.clear();
    return t;
  }();
  if (why) *why = error;
  return table;
}

std::vector<std::string> old_install_app_ids(const std::string& setup_guid, const std::string& release_guid) {
  std::vector<std::string> out = {"{" + setup_guid + "}"};
  if (!release_guid.empty() && release_guid != setup_guid) out.push_back("{" + release_guid + "}");
  return out;
}

rekit::OldInstallGame old_install_game(const std::vector<std::string>& app_ids, const std::string& user, const std::vector<std::string>& folders) {
  rekit::OldInstallGame g;
  g.key = "mw1r";
  g.app_ids = app_ids;
  g.user_folder = user;
  g.known_files = known_files();
  if (!folders.empty()) {
    g.folders = folders;
  } else {
    rekit::FamilyRoot root;
    g.folders = old_install_folders(program_files_bases(), rekit::read_family_root(&root) ? root.root : std::string());
  }
  return g;
}

}  // namespace mw1o::setup
