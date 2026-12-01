# Android Build CI

This repository contains a manually triggered GitHub Actions workflow for building installable Android artifacts (APK / AAB) from the current repository or from another target repository.

[中文说明](README-zh_CN.md)

---

## Project detection and automatic routing

When using the builder for the first time or when the target repository's Android project type is unknown, start with **auto.yml (Auto Android Build)**. It inspects the target repository and routes the exact checked-out source SHA to a supported build adapter:

| Workflow | Project type | Output |
|---|---|---|
| auto.yml | Automatically detects and routes supported projects | Depends on project type |
| android.yml | Root Android Gradle Application project | APK / AAB |
| flutter.yml | Root Flutter project with an Android platform directory | APK / AAB |
| godot.yml | Root Godot 4.x project (GDScript and .NET/C#) | Android APK |

Automatic detection is not speculative source-to-source conversion for arbitrary repositories. The detector recognizes Flutter, Godot, and native Android projects, and avoids routing React Native, Capacitor, Cordova, Unity, .NET MAUI, Android-library-only, or unknown Gradle projects into the plain native Gradle workflow. Types without an adapter fail with the detected evidence and reason. Supporting them requires a framework-specific toolchain plus build/export steps; changing the Gradle command alone is not sufficient.

The three dedicated workflows can also be run directly. Flutter SDK resolution respects an exact version from .fvmrc, .fvm/fvm_config.json, pubspec.yaml, or the Flutter revision in .metadata first; it selects the latest stable release only when no project pin exists. The selected SDK is checked against the Dart/Flutter lower bounds in pubspec.lock, and flutter pub get --enforce-lockfile is used when a lockfile is present. Flutter Android builds use the Skia compatibility renderer by default to avoid Impeller/Vulkan startup black screens on some devices; set android_renderer to impeller in flutter.yml to opt in. This only modifies AndroidManifest.xml in the temporary CI checkout and is not written back to the target repository.

Godot CI reads the engine version from Godot.NET.Sdk when available, otherwise from project.godot; it reuses an existing Android export preset or creates a temporary CI preset with ARM64 enabled. For Godot C# Android exports, the workflow checks the .NET Target Framework against the engine version and, when needed, adjusts .csproj and global.json only in the temporary CI checkout. It does not commit these changes to the target repository. The current mapping uses net9.0 for Godot 4.5–4.7 and net10.0 for Godot 4.8+. It also enables rendering/textures/vram_compression/import_etc2_astc in the temporary project.godot, as required for Android export; the target repository is not modified.

The generated Android preset is intentionally minimal and ARM64-only. Release exports need a project Android export preset with a valid release keystore configured; the workflow does not inject signing credentials into the project. Prefer keeping keystore files and credentials outside the source repository.

The Android route in `auto.yml` forwards the full native `android.yml` build configuration, including extra Gradle arguments, signing policy, CI compatibility command, pre-build command, Go version, Release publishing, Linux/macOS/Windows runner OS, JDK, NDK, and Gradle versions. These Android-specific inputs apply only when routing to the native Android adapter. `build_type=aab` is supported by Android and Flutter; Godot currently exports APK only and reports AAB as unsupported. Runner OS selection controls Android test/build jobs; detection, matrix resolution, and Release jobs remain on Ubuntu.
## What this workflow does

The workflow defined in `android.yml`:

- Runs from `workflow_dispatch` manual inputs.
- Checks out a target repository with configurable submodule mode: disabled, direct, or recursive (default).
- Verifies the requested submodules after checkout and reports initialization or permission failures clearly.
- Uses the target repository default branch when `branch` is empty.
- Supports a `CHECKOUT_TOKEN` secret for private repositories or private submodules, and falls back to `github.token` for normal access.
- Sets up Temurin JDK, a configurable Gradle CLI fallback, Android NDK, and Gradle cache through the shared `.github/actions/android-ci-prepare` composite action used by setup, test, and build jobs.
- Installs stable NDK revisions through Google's Android SDK Manager; known preview revisions use Google's official NDK release archives with pinned SHA-1 checksums, followed by full toolchain verification.
- Keeps shared CI logic in `.github/actions/android-ci-prepare/` and `.github/scripts/android-ci/` so NDK verification, pre-build resolution, Gradle option parsing, unsigned option handling, and summary rendering are not duplicated across jobs.
- Resolves source metadata: branch/ref, full SHA, short SHA, repository name, and version name.
- Reads `gradle.properties` for `versionName`, `VERSION_NAME`, or `version`; if none is found, the GitHub run number is used as `version_name`.
- Uses Gradle task introspection to detect Android application modules and real build variants.
- Builds matching variants through a matrix.
- Optionally runs a full `gradle build` test job before the build matrix.
- Optionally runs a pre-build shell command, including an auto mode for NekoBox-style `libcore` builds.
- Uploads APK / AAB files as GitHub Actions artifacts.
- Optionally publishes a GitHub Release in the repository that runs this workflow.

## Workflow files

Place the workflow and helper scripts at:

```text
.github/workflows/auto.yml
.github/workflows/android.yml
.github/workflows/flutter.yml
.github/workflows/godot.yml
.github/workflows/toolchain-tests.yml
.github/scripts/project-router/detect-project.py
.github/actions/android-ci-prepare/action.yml
.github/scripts/android-ci/ndk_versions.py
.github/scripts/android-ci/verify-ndk.sh
.github/scripts/android-ci/resolve-prebuild.py
.github/scripts/android-ci/run-prebuild.sh
.github/scripts/android-ci/parse-gradle-options.py
.github/scripts/android-ci/resolve-signing.py
.github/scripts/android-ci/unsigned_gradle_options.py
.github/scripts/android-ci/run-gradle.sh
.github/scripts/android-ci/print-workflow-inputs.py
```

The workflow checks out the workflow repository at `github.sha` into a separate helper path, then checks out the target repository. This keeps the composite action and helper scripts versioned with the workflow even when `repository` points to another target repository.

Shared helper responsibilities:

| Path | Responsibility |
|---|---|
| `.github/actions/android-ci-prepare/action.yml` | Shared JDK/NDK verification, optional pre-build resolution, Go setup, pre-build cache, and pre-build execution for `setup-matrix`, `test`, and `build`. |
| `.github/scripts/android-ci/ndk_versions.py` | Single NDK alias-to-full-revision map used by NDK verification. |
| `.github/scripts/android-ci/verify-ndk.sh` | Validates or repairs the requested NDK and exports `ANDROID_NDK_HOME` / `ANDROID_NDK_ROOT`. |
| `.github/scripts/android-ci/resolve-prebuild.py` and `run-prebuild.sh` | Resolve and run optional pre-build commands. |
| `.github/scripts/android-ci/parse-gradle-options.py` | Normalize raw `build_options` into a JSON array once. |
| `.github/scripts/android-ci/resolve-signing.py` | Detect whether signing should stay enabled or fall back to unsigned mode. |
| `.github/scripts/android-ci/unsigned_gradle_options.py` | Single implementation of effective `-Punsigned` detection and appending. |
| `.github/scripts/android-ci/run-gradle.sh` | Runs Gradle with the resolved options and signing retry behavior. |
| `.github/scripts/android-ci/print-workflow-inputs.py` | Renders the workflow step summary and console input report from one JSON object. |

## Inputs

| Input | Description | Type | Default |
|---|---|:---:|:---:|
| **repository** | Target repository in `owner/repo` format. Leave empty to use the repository that runs this workflow. | `string` | empty |
| **branch** | Target branch, tag, or SHA. Leave empty to use the target repository default branch. | `string` | empty |
| **submodules** | Git submodule checkout mode: `false` disables submodules, `true` checks out direct submodules, and `recursive` includes nested submodules. | choice: `false`, `true`, `recursive` | `recursive` |
| **module** | Target module: `auto` detects the only primary Application module, `all` builds every detected Application module, or provide a module such as `manager`, `:manager`, or a comma-separated explicit list. | `string` | `auto` |
| **build_flavor** | Build flavor filter(s), comma-separated. Leave empty to accept all flavors. Matching is normalized and substring-based. | `string` | empty |
| **build_type** | Build output selector. | choice: `debug`, `release`, `aab`, `all` | `debug` |
| **build_options** | Extra Gradle arguments appended to `gradle build` and build tasks. Accepts shell-style quoting or a JSON array of strings. | `string` | empty |
| **signing** | Whether release signing is allowed. Defaults to disabled; release/AAB tasks use `-Punsigned` unless a complete signing config is detected. Debug tasks keep Gradle/Android's default debug signing and only retry with `-Punsigned` after a signing-related failure. | `boolean` | `false` |
| **pre_build_command** | Pre-build command before Gradle. Use `auto`, `none`, `skip`, or a custom shell command. | `string` | `auto` |
| **ci_compat_command** | Bash command run in the temporary source checkout to patch source or Gradle configuration for CI. Changes are not committed to the target repository. Runs in each test/build job before Rust target detection and the pre-build command. | `string` | empty |
| **go_version** | Go version passed to `actions/setup-go` when the pre-build command needs Go. | `string` | `stable` |
| **build_test** | Run a separate `gradle build` job before the build matrix. | `boolean` | `false` |
| **upload_release** | Publish a GitHub Release after successful builds. | `boolean` | `false` |
| **os_version** | Runner image for test/build jobs. `setup-matrix` and `release` stay on `ubuntu-latest`. | choice: `ubuntu-latest`, `ubuntu-24.04`, `ubuntu-22.04`, `macos-latest`, `macos-26`, `macos-15`, `macos-26-intel`, `macos-15-intel`, `windows-latest`, `windows-2025`, `windows-2022` | `ubuntu-latest` |
| **jdk_version** | JDK version. `auto` selects a JDK compatible with the detected AGP and Gradle versions; a number overrides it. | choice: `auto`, `8`, `11`, `17`, `21`, `25`, `26`, `27` | `auto` |
| **ndk_version** | Android NDK alias. | choice: `r29`, `r28c`, `r27d`, `r26d`, `r25c`, `r24`, `r23c`, `r22b`, `r21e`, `r20b` | `auto` |
| **gradle_version** | `auto` uses the Wrapper declaration when present, otherwise the detected AGP minimum; if neither is available it uses `8.14.3`. Manual selection applies only when no Wrapper declaration exists. | choice: `auto`, `2.10`, `2.14.1`, `3.3`, `3.5`, `4.1`, `4.10.3`, `5.6.4`, `6.9.4`, `7.0`, `7.6.4`, `8.0`, `8.2`, `8.4`, `8.6`, `8.7`, `8.9`, `8.11.1`, `8.14.3`, `9.1.0`, `9.4.0`, `9.6.0`, `9.8.2` | `auto` |

## Runner behavior

`os_version` controls only the `test` and `build` jobs. The lightweight `setup-matrix` job and the final `release` job always run on `ubuntu-latest` so module discovery and release publishing remain stable.

Available runner labels include Linux x64, macOS (Apple Silicon / Intel), and Windows x64 runners:

| Runner label | Platform / architecture | Suggested use |
|---|---|---|
| `ubuntu-latest` | Linux x64, GitHub's current stable Ubuntu image | Default Android builds. |
| `ubuntu-24.04` | Linux x64, pinned Ubuntu 24.04 | Reproducible Linux x64 builds. |
| `ubuntu-22.04` | Linux x64, pinned Ubuntu 22.04 | Older toolchain compatibility. |
| `macos-latest` | macOS arm64, GitHub's current stable macOS image | macOS build validation without pinning a version. |
| `macos-26` | macOS arm64, pinned macOS 26 | Reproducible Apple Silicon builds. |
| `macos-15` | macOS arm64, pinned macOS 15 | Apple Silicon builds requiring macOS 15. |
| `macos-26-intel` | macOS Intel x86_64, pinned macOS 26 | x86_64 macOS builds. |
| `macos-15-intel` | macOS Intel x86_64, pinned macOS 15 | x86_64 macOS builds with older macOS 15 image. |
| `windows-latest` | Windows Server 2025 x64, GitHub's current stable Windows image | Native Windows toolchain validation. |
| `windows-2025` | Windows Server 2025 x64 | Pinned Windows Server 2025 build environment. |
| `windows-2022` | Windows Server 2022 x64 | Builds requiring the older Windows environment. |

The shared preparation action sets up JDK and Android SDK command-line tools, then installs and verifies the requested NDK in every job that needs Android tooling: stable revisions use Google's SDK Manager, while configured preview revisions use their checksum-pinned official release archives. `setup-matrix` calls it with `run_prebuild=false`; `test` and `build` call it with `run_prebuild=true` so they also resolve, cache, and run pre-build steps. The `test` and `build` jobs also scan Cargo projects and Gradle/Cargo configuration, then install only the Rust standard-library targets required by explicit Android target triples or Android ABI filters. The target list, Cargo manifests, installation status, and failures are written to the Job Summary.

The NDK verification helper detects the host OS and checks the matching NDK toolchain directory: `linux-x86_64` on Linux, `darwin-x86_64` on macOS, and `windows-x86_64` on Windows. Windows invokes `sdkmanager.bat` through Git Bash, verifies `llvm-strip.exe`, and converts SDK/NDK paths for native Windows Gradle processes. NDK version defaults to `auto`: `.github/scripts/android-ci/resolve-ndk.py` reads the target project's Gradle `ndkVersion` declarations (Groovy/Kotlin DSL, common root variables, Gradle properties and version-catalog references), then resolves the SDK install directory's base revision and `source.properties` package revision separately. If no declaration exists, it falls back to `r27d`. Conflicting or unresolved declarations fail with an actionable error instead of silently installing the wrong NDK. A manually selected NDK always overrides project detection. Stable revisions are installed through `sdkmanager`. Preview releases known to `.github/scripts/android-ci/ndk_versions.py` are downloaded from Google's official NDK release archive, checked against the published SHA-1 checksum, and extracted into the base-revision directory. For example, Gradle's `29.0.13113456` maps to `Pkg.Revision=29.0.13113456-beta1`; its official Linux ZIP is downloaded directly from `dl.google.com`, while the SDK install directory remains `ndk/29.0.13113456`. Verification requires both the expected `Pkg.BaseRevision` and `Pkg.Revision`, plus the host-specific LLVM toolchain binary, before exposing `ANDROID_NDK_HOME` / `ANDROID_NDK_ROOT`. The real NDK beta archive download, checksum, extraction, metadata, and toolchain are exercised by the toolchain test workflow.

Pre-build cache keys include `runner.os`, `runner.arch`, repository name, source SHA, requested NDK, Go version, and a runtime SHA256 over `run`, `buildScript`, and `libcore`. This avoids using `hashFiles(...)` inside the composite action and prevents macOS Intel, macOS arm64, and Linux runs from sharing incompatible cached outputs.


## Gradle and JDK compatibility

The workflow resolves the Android toolchain before invoking Gradle:

1. A checked-in `gradlew` script and its `gradle-wrapper.properties` declaration take priority. When the script is absent but the properties file exists, the declared distribution is installed as a CLI instead of jumping to the latest Gradle.
2. Without a Wrapper declaration, the workflow detects AGP from buildscript classpaths, plugin DSL declarations, Gradle properties/variables, and `gradle/*.versions.toml` catalogs. It selects the minimum Gradle version from Android's compatibility table.
3. If neither AGP nor Wrapper metadata can be detected, `gradle_version=auto` uses the built-in default `8.14.3`. A manual `gradle_version` selection is only a fallback override; it does not rewrite a project's Wrapper.
4. `jdk_version=auto` selects a JDK from the intersection of the selected Gradle runtime range, the AGP minimum, and project compiler/toolchain requirements such as `sourceCompatibility`, `targetCompatibility`, Java toolchains, and Kotlin `jvmToolchain`. If no single JDK can satisfy those constraints, resolution fails before the build; manually forced incompatible versions are reported as warnings.
5. Detection states are `detected`, `unknown`, and `not-present`. If `gradlew` exists but its Wrapper Gradle version cannot be read, automatic JDK selection stops and requires an explicit `jdk_version`; you can also set `gradle_version` manually to bypass the unknown Wrapper and use the CLI.
6. When both AGP and Wrapper versions are unknown, compatibility is never reported as verified, and unknown values are never used in version comparisons.

The built-in Gradle fallback menu includes representative releases from Gradle 2.x through 9.x: `2.10`, `2.14.1`, `3.3`, `3.5`, `4.1`, `4.10.3`, `5.6.4`, `6.9.4`, `7.0`, `7.6.4`, `8.0`, `8.2`, `8.4`, `8.6`, `8.7`, `8.9`, `8.11.1`, `8.14.3`, `9.1.0`, `9.4.0`, and `9.6.0`. AGP auto-detection can choose an exact minimum version outside this menu when required.

Gradle versions below 6.0 use a legacy distribution/cache path to avoid relying on modern Gradle setup instrumentation. Wrapper files are never rewritten or generated in the target repository.

## Workflow graph and summary

The Actions visualization uses informative job names: the setup node identifies the target and module filter, while Test/Build nodes show the resolved AGP, Gradle and JDK versions (Build nodes also show the module and task). Before the resolved-input table and Mermaid toolchain graph, the GitHub Job Summary writes an `Android module detection` section with the requested mode, all Gradle subprojects, Application candidates, final selection and reason, and relevant tasks. This diagnostic section is retained even when module detection fails. Android Rust target preparation is reported in a separate summary section with installed targets and status.

## Build type behavior

| `build_type` | Gradle tasks matched | Output |
|---|---|---|
| `debug` | `assemble*Debug` | APK |
| `release` | `assemble*Release` | APK |
| `aab` | `bundle*Release` | AAB |
| `all` | `assemble*Debug`, `assemble*Release`, `bundle*Release` | APK and AAB |

Notes:

- AAB output is release-only.
- `install*` tasks are used only to help detect installable application modules; they are not built directly.
- Multi-flavor Gradle variants are represented by the flavor part of the Gradle task name, for example `assembleFreeGoogleRelease` has flavor `FreeGoogle`.

## Module and flavor behavior

### Modules

- Module names are normalized to Gradle path format. For example, `app` becomes `:app`.
- `module=auto` (the default) scans every Gradle subproject and recognizes installable Android Application modules through `install*` or non-AAR `bundle*` tasks. If there is exactly one candidate, it is selected regardless of its name (for example, `:manager`).
- If auto-detection finds multiple Application candidates, the workflow does not guess based on directory names: it fails and lists the candidates. Specify one or more modules explicitly, or use `module=all` to build every candidate.
- Explicit module lists accept comma-separated names or Gradle paths. Every requested module must exist in `./gradlew projects` and expose installable Application tasks.
- The Job Summary includes the requested mode, all Gradle subprojects, Application candidates, the final selection and its reason, and relevant tasks. This diagnostic section is written before module-resolution failures too.

### Flavors

- `build_flavor` accepts comma-separated filters such as `free,paid`.
- Flavor matching is case-insensitive after removing non-alphanumeric characters.
- The workflow treats a filter as matching when it is contained in the normalized Gradle flavor name.
- If no variants match the requested module, flavor, and build type filters, the workflow fails fast and prints available tasks.


## Build options behavior

`build_options` is normalized once in `setup-matrix` and reused by the test and build jobs as a JSON array. This catches quoting mistakes before the build matrix starts and avoids each job reparsing the raw input differently. The same normalized JSON array is also passed to the signing and unsigned-option helpers, so all jobs make decisions from the same parsed argument list.

Supported formats:

```text
--info --scan '-Pchannel=free beta'
["--info", "--scan", "-Pchannel=free beta"]
```

The shell-style form uses POSIX shell-like parsing, so quoted values with spaces are preserved. Empty arguments and newline-containing arguments are rejected.

## Signing behavior

`signing` defaults to `false`. The workflow no longer appends `-Punsigned` globally during setup; instead `run-gradle.sh` applies it only to release/AAB or aggregate tasks such as `build`, `assemble`, and `bundle`. Debug tasks keep Gradle/Android's default debug keystore behavior. The effective unsigned handling is centralized in `.github/scripts/android-ci/unsigned_gradle_options.py`, so `resolve-signing.py` and `run-gradle.sh` use the same rules for explicit `-Punsigned`, `-Punsigned=true`, and `-Punsigned=false`.

When `signing=true`, the workflow checks the target repository and the workflow repository's GitHub Secrets/Variables during `setup-matrix`. Signing stays enabled only when a complete signing config is detected. If no complete config is found, even when `build.gradle` / `build.gradle.kts` declares a `signingConfig`, release/AAB and aggregate tasks fall back to `-Punsigned` to avoid failures caused by missing keystores, aliases, or passwords. Non-release tasks are not overridden up front; if one fails with a signing-related error, it is retried once with `-Punsigned` as a safety net.

Detected sources include:

- Target-repository files such as `keystore.properties`, `key.properties`, `signing.properties`, `release.properties`, `gradle.properties`, keystore files, and signing declarations in Gradle files.
- Complete signing properties passed in `build_options`, such as `-Pandroid.injected.signing.*` or common signing property names.
- Workflow repository Secrets/Variables using common groups such as `SIGNING_KEYSTORE_BASE64` + `SIGNING_STORE_PASSWORD` + `SIGNING_KEY_ALIAS` + `SIGNING_KEY_PASSWORD`, `KEYSTORE_BASE64` + `KEYSTORE_PASSWORD` + `KEY_ALIAS` + `KEY_PASSWORD`, `RELEASE_KEYSTORE_BASE64` + `RELEASE_STORE_PASSWORD` + `RELEASE_KEY_ALIAS` + `RELEASE_KEY_PASSWORD`, `ANDROID_INJECTED_SIGNING_*`, and similar variants.

Logs and step summaries show only variable names/sources, never secret values.

## Pre-build command behavior

## CI compatibility command

`ci_compat_command` handles target-project CI compatibility issues without modifying or pushing the upstream repository. It runs as Bash in the temporary target checkout. When `build_test` is enabled, the test job and each build job execute it independently, so patches should be repeatable and self-contained.

For example, to avoid a collision between a project-defined `PAGE_SIZE` constant and the Android NDK system-header macro, a CI-only patch can rename the project constant and its references:

```bash
python3 - <<'PY'
from pathlib import Path

root = Path('src/core')
for path in [*root.rglob('*.h'), *root.rglob('*.hpp'), *root.rglob('*.cpp')]:
    text = path.read_text(encoding='utf-8')
    updated = text.replace('PAGE_SIZE', 'kPageSize')
    if updated != text:
        path.write_text(updated, encoding='utf-8')
PY
```

This is a temporary build workaround; the permanent fix should still be made in the target project. `ci_compat_command` currently provides one command before build preparation, not arbitrary pre/post insertion around individual internal steps. Step-level command hooks are deferred for a later design. Custom commands execute arbitrary Bash and should only be supplied by trusted maintainers.


`pre_build_command` is resolved by the shared `.github/scripts/android-ci/resolve-prebuild.py` helper before the test job and before each build matrix job.

| Value | Behavior |
|---|---|
| empty / `none` / `skip` | Do not run a pre-build command. |
| `auto` | If both `./run` and `libcore/build.sh` exist, run `./run lib core`; otherwise do nothing. |
| any other value | Run the value as a shell command with `bash -eo pipefail -c`. |

When auto mode detects a NekoBox-style `libcore` build:

- Go is installed with the requested `go_version`.
- `app/libs/libcore.aar` is used as the expected output and cache path.
- `./run`, `libcore/*.sh`, and `buildScript/*.sh` are made executable when present.
- If the cached output already exists, the pre-build command is skipped.
- If the command finishes but the expected output is missing, the job fails.

For manual commands, Go is installed when the command text contains `go`, `gomobile`, or `./run lib core`.

> Security note: custom `pre_build_command` is arbitrary shell. Only allow trusted maintainers to trigger this workflow with custom commands.

## Test job

When `build_test=true`, the workflow runs a separate `test` job before the build matrix:

```bash
./gradlew build   # when the project has a Wrapper
gradle build      # automatic fallback when ./gradlew is absent
```

The test job checks out the exact source SHA resolved by `setup-matrix`, sets up JDK/NDK, optionally runs the same pre-build flow, and then runs the full Gradle build.

## Build artifacts

Each build matrix entry runs one Gradle task:

```bash
./gradlew <module>:<gradle_task> --no-daemon --stacktrace <per-task Gradle options>
# or use "gradle" with the same arguments when ./gradlew is absent
```

Artifacts are uploaded from the matching module directory:

```text
<module_dir>/build/outputs/**/*.apk
<module_dir>/build/outputs/**/*.aab
```

Artifact names include:

```text
<repository-name>-<module>-<flavor>-<debug|release|aab>-<UTC timestamp>
```

The flavor part is omitted when the variant has no flavor.

## Release behavior

`upload_release=false` only uploads workflow artifacts.

`upload_release=true` creates or updates a GitHub Release after all build matrix jobs succeed:

- Release repository: the repository that runs this workflow.
- Tag: `v<version_name>`.
- Release name: `<repository_name> v<version_name>`.
- Release files: downloaded build artifacts matching `<repository_name>-*`.

The release job uses `contents: write`; other jobs use read-only contents permission.

## Workflow summary

The workflow passes resolved inputs to `.github/scripts/android-ci/print-workflow-inputs.py` as a single `WORKFLOW_INPUTS_JSON` object. The script uses that one object to render both the GitHub step summary and the console report, then appends dynamic NDK fields such as the resolved revision and `ANDROID_NDK_HOME`. This avoids maintaining separate field lists for environment wiring, Markdown output, and console output.

The summary contains:

- Resolved repository and repository name.
- Branch input and resolved branch/ref.
- Source SHA.
- Module, flavor, build type, raw build options, base Gradle options, per-task signing decision, unsigned scope, pre-build command, and Go version.
- Build/test/release options.
- Runner label, JDK, requested NDK, resolved NDK revision, `ANDROID_NDK_HOME`, configured Gradle CLI fallback version, and submodule mode.
- Version name.
- Final build matrix with module, flavor, build type, artifact type, Gradle task, and artifact name.

## Examples

### 1. Auto-detect and build the primary Application module

```yaml
repository: ""
branch: ""
module: auto
build_type: debug
signing: false
```

Auto mode selects the module only when exactly one installable Application candidate is detected, regardless of its module name (for example, `:manager`).

### 2. Build a release AAB from another repository

```yaml
repository: some-owner/some-repo
branch: main
module: app
build_type: aab
signing: true
upload_release: true
```

### 3. Build multiple modules and flavors

```yaml
module: app,store
build_flavor: free,paid
build_type: all
```

### 4. Run a NekoBox-style pre-build automatically

```yaml
module: app
build_type: release
pre_build_command: auto
go_version: stable
```

### 5. Run a custom pre-build command

```yaml
module: app
build_type: release
pre_build_command: ./scripts/prepare-native-libs.sh
```

## Triggering from another CI

Use GitHub's `workflow_dispatch` API.

Request:

```bash
POST /repos/{owner}/{repo}/actions/workflows/android.yml/dispatches
```

Example payload:

```json
{
  "ref": "main",
  "inputs": {
    "repository": "owner/repo",
    "branch": "main",
    "module": "app",
    "build_flavor": "free,paid",
    "build_type": "all",
    "build_options": "--info '-Pchannel=free beta'",
    "signing": "false",
    "pre_build_command": "auto",
    "go_version": "stable",
    "build_test": "true",
    "upload_release": "false",
    "os_version": "ubuntu-latest",
    "jdk_version": "21",
    "ndk_version": "r27d",
    "gradle_version": "8.14.3",
    "submodules": "recursive"
  }
}
```

Authentication can use:

- GitHub Personal Access Token
- GitHub App token
- Any token with permission to dispatch workflows in the workflow repository

For private target repositories or private recursive submodules, add a repository secret named `CHECKOUT_TOKEN` with read access to the target repository and its submodules.

### GitHub CLI

```bash
gh workflow run android.yml \
  --repo owner/workflow-repo \
  -f repository=owner/target-repo \
  -f branch=main \
  -f module=app \
  -f build_flavor=free,paid \
  -f build_type=all \
  -f build_options="--info '-Pchannel=free beta'" \
  -f signing=false \
  -f pre_build_command=auto \
  -f go_version='stable' \
  -f build_test=true \
  -f upload_release=false \
  -f os_version=ubuntu-latest \
  -f jdk_version=21 \
  -f ndk_version=r27d \
  -f gradle_version=8.14.3 \
  -f submodules=recursive
```

## Common failure causes

- Target repository not found or access denied.
- Target branch, tag, or SHA not found.
- Private repository or submodule requires a `CHECKOUT_TOKEN` that can read every target and submodule repository.
- A submodule remains uninitialized or points at an unavailable commit; inspect `.gitmodules` URLs and the `CHECKOUT_TOKEN` permissions.
- An unusual or unsupported AGP declaration may need an explicit `gradle_version` fallback and/or `jdk_version` override.
- Module name typo or module does not exist in Gradle's `projects` output.
- Requested module is not an installable Android application module.
- Requested flavor/build type combination does not exist.
- `build_options` has invalid shell quoting / JSON syntax, or contains arguments that Gradle does not understand.
- `signing=true` was selected but signing variables/repository config are incomplete; the workflow falls back to `-Punsigned` for release/AAB/aggregate tasks, but the target project also needs to support that unsigned property.
- Custom `pre_build_command` fails.
- Auto pre-build mode runs but does not produce `app/libs/libcore.aar`.
- The requested NDK cannot be downloaded from its SDK Manager package or configured official preview archive, its archive checksum does not match, the host-specific toolchain is missing, or final verification fails.

## License

[MIT License](./LICENSE)

    Copyright (c) 2026 shiguobaona

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in
    all copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
