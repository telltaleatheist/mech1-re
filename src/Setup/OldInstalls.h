#pragma once
// Earlier Setups' folders no uninstaller points to any more (re-setup-kit's old_install.h and docs/plan-old-installs.md):
// the folders this game's Setups ever defaulted to, the AppId, and the 1.0.0-1.0.2 Setups' known-files table (they
// wrote no rebuild-files.sha256), for rekit::clear_old_installs at a start that plays.
#include <string>
#include <vector>

#include <rekit/manifest.h>
#include <rekit/old_install.h>

namespace mw1o::setup {

// The game's folder name under each place a Setup put it: every Setup before the family folder (1.0.0-1.1.2), straight
// under Program Files or the user's Programs folder; since, under BattleTech.
inline constexpr const char* kOldDefaultFolder = "MechWarrior 1 Rebuild";

// Where the Setups put the game, from `bases` (Program Files, Program Files (x86), the user's Programs folder) and the
// recorded family root ("" none): <base>/MechWarrior 1 Rebuild, <base>/BattleTech/MechWarrior 1 Rebuild, <root>/MechWarrior
// 1 Rebuild, each once.
std::vector<std::string> old_install_folders(const std::vector<std::string>& bases, const std::string& family_root);

// This system's bases: on Windows its Program Files, Program Files (x86) and the user's Programs folder (UTF-8); none
// elsewhere (Setups are Windows').
std::vector<std::string> program_files_bases();

// The 1.0.0-1.0.2 Setups' files with every SHA-256 each had (tools/package/known-files.txt, compiled in). Empty, with
// `why`, if it can't be read (a build fault its test catches).
const std::vector<rekit::ManifestEntry>& known_files(std::string* why = nullptr);

// The game for rekit::clear_old_installs: `folders` (else this system's: old_install_folders of program_files_bases and
// the family record), the Setup's AppId `app_id` ("{GUID}"), the table, the user folder for its program record.
rekit::OldInstallGame old_install_game(const std::string& app_id, const std::string& user,
                                       const std::vector<std::string>& folders = {});

}  // namespace mw1o::setup
