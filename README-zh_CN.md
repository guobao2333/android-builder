# Android Build CI

此仓库包含一个手动触发的 GitHub Actions 工作流，用于从当前仓库或其他目标仓库构建 Android 可安装产物（APK / AAB）。

[English README](README.md)

---

Auto Android 的 Android 路由会完整转发原生 `android.yml` 的构建参数，包括额外 Gradle 参数、签名策略、CI 兼容命令、pre-build 命令、Go 版本、Release 上传、Linux/macOS/Windows Runner OS、JDK、NDK 和 Gradle 版本；这些 Android 专用参数仅在路由到原生 Android 适配器时生效。`build_type=aab` 也可用于 Android/Flutter；Godot 当前只导出 APK，选择 AAB 时会明确提示不支持。Runner OS 只控制 Android 的 test/build jobs，探测、矩阵解析和 Release job 仍使用 Ubuntu。
## 项目识别与自动路由

首次使用或不确定目标仓库属于哪种 Android 工程时，优先运行 **auto.yml（Auto Android Build）**。它会先检查目标仓库，再把同一份源码 SHA 路由到已支持的构建适配器：

| Workflow | 项目类型 | 产物 |
|---|---|---|
| auto.yml | 自动识别并路由已支持的项目 | 按项目类型 |
| android.yml | 根目录 Android Gradle Application 工程 | APK / AAB |
| flutter.yml | 根目录 Flutter 工程，且包含 Android 平台目录 | APK / AAB |
| godot.yml | 根目录 Godot 4.x 工程（GDScript 和 .NET/C#） | Android APK |

自动识别不是对任意源码进行猜测式转换。当前识别器会优先识别 Flutter、Godot 和原生 Android，并避免把 React Native、Capacitor、Cordova、Unity、.NET MAUI、纯 Android Library 或未知 Gradle 项目误送到原生 Gradle 工作流。尚无适配器的类型会明确失败并说明检测依据；要构建这类项目，需要增加其框架专用工具链与构建/导出步骤，而不是简单修改 Gradle 命令。

三个专用 workflow 也可以单独运行。Flutter SDK 解析优先遵循 .fvmrc、.fvm/fvm_config.json、pubspec.yaml 中的精确 Flutter 版本，以及 .metadata 中的 Flutter revision；只有没有项目版本锚点时才选择最新 stable。解析结果还会与 pubspec.lock 的 Dart/Flutter SDK 下限核对，并在存在锁文件时使用 flutter pub get --enforce-lockfile。 Flutter Android 默认使用 Skia 兼容渲染后端，以规避部分设备上的 Impeller/Vulkan 启动黑屏；可以在 flutter.yml 中把 android_renderer 改为 impeller。该设置只修改 CI 临时 checkout 的 AndroidManifest.xml，不回写目标仓库。

Godot CI 优先从 Godot.NET.Sdk 读取引擎版本，否则读取 project.godot；它会复用现有 Android 导出预设，或创建仅用于 CI 工作区的 ARM64 预设。Godot C# Android 导出会根据引擎版本检查 .NET Target Framework；必要时只在 CI 临时 checkout 中调整 .csproj 和 global.json，不会提交回目标仓库。当前映射为 Godot 4.5–4.7 使用 net9.0、Godot 4.8+ 使用 net10.0。 同时会在临时 project.godot 中启用 rendering/textures/vram_compression/import_etc2_astc，这是 Android 导出要求；不会回写目标仓库。

自动生成的 Android 预设仅包含最小化的 ARM64 配置。Release 导出需要项目已有的 Android 导出预设，并预先配置有效的 release keystore；当前 workflow 不会把签名凭据注入项目。建议将 keystore 文件和凭据保存在源码仓库之外。

## 工作流运行原理概览

`android.yml` 此工作流会：

- 通过 `workflow_dispatch` 手动输入触发。
- 拉取目标仓库，支持关闭、仅拉取直接 submodule 或递归拉取（默认）三种模式。
- checkout 后显式校验 submodule 状态，并在初始化或权限失败时给出诊断信息。
- 当 `branch` 为空时，使用目标仓库的默认分支。
- 支持通过 `CHECKOUT_TOKEN` secret 访问私有仓库或私有 submodules；未配置时回退到 `github.token`。
- 通过共享的 `.github/actions/android-ci-prepare` composite action 设置 Temurin JDK、Gradle CLI 兜底版本、Android NDK 和 Gradle 缓存；setup、test、build jobs 共用同一套准备流程。
- 稳定版 NDK 通过 Android SDK Manager 安装；已知预览版则使用 Google 官方 NDK 发布归档和固定 SHA-1 校验，再检查完整宿主工具链。
- 将公共 CI 逻辑放在 `.github/actions/android-ci-prepare/` 和 `.github/scripts/android-ci/` 中，避免 NDK 校验、pre-build 解析、Gradle 参数解析、unsigned 参数处理和 summary 渲染在多个 job 中重复。
- 解析源码元信息：branch/ref、完整 SHA、短 SHA、仓库名和版本名。
- 从 `gradle.properties` 读取 `versionName`、`VERSION_NAME` 或 `version`；都不存在时使用 GitHub run number 作为 `version_name`。
- 通过 Gradle task introspection 识别 Android Application 模块和真实 build variants。
- 使用 matrix 并行构建匹配的 variants。
- 可选先运行一次完整的 `gradle build` 测试任务。
- 可选在 Gradle 构建前运行 pre-build 命令，包括适配 NekoBox 风格 `libcore` 构建的 auto 模式。
- 默认只对 release/AAB 或 `build`/`assemble`/`bundle` 这类聚合任务追加 `-Punsigned`；debug 保留 Android/Gradle 默认测试签名，只有失败且疑似签名问题时才重试兜底。
- 上传 APK / AAB 为 GitHub Actions artifacts。
- 可选在运行此 workflow 的仓库中发布 GitHub Release。

## 工作流文件

将工作流和 helper 脚本放在：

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

workflow 会把运行 workflow 的仓库按 `github.sha` checkout 到单独的 helper 目录，然后再 checkout 目标仓库。这样即使 `repository` 指向其他仓库，composite action 和 helper 脚本也始终与当前 workflow 版本一致。

共享 helper 职责：

| 路径 | 职责 |
|---|---|
| `.github/actions/android-ci-prepare/action.yml` | 为 `setup-matrix`、`test`、`build` 共享 JDK/NDK 校验、可选 pre-build 解析、Go 安装、pre-build 缓存和 pre-build 执行。 |
| `.github/scripts/android-ci/ndk_versions.py` | 统一维护 NDK alias 到完整 revision 的映射。 |
| `.github/scripts/android-ci/verify-ndk.sh` | 校验或修复请求的 NDK，并导出 `ANDROID_NDK_HOME` / `ANDROID_NDK_ROOT`。 |
| `.github/scripts/android-ci/resolve-prebuild.py` 和 `run-prebuild.sh` | 解析并执行可选前置构建命令。 |
| `.github/scripts/android-ci/parse-gradle-options.py` | 将原始 `build_options` 统一规范化为 JSON 数组。 |
| `.github/scripts/android-ci/resolve-signing.py` | 判断是否保持签名构建，或回退到 unsigned 模式。 |
| `.github/scripts/android-ci/unsigned_gradle_options.py` | 统一实现有效 `-Punsigned` 的识别与追加。 |
| `.github/scripts/android-ci/run-gradle.sh` | 使用解析后的参数运行 Gradle，并处理签名失败重试。 |
| `.github/scripts/android-ci/print-workflow-inputs.py` | 从同一个 JSON 对象渲染 workflow step summary 和控制台输入报告。 |

## 输入参数

| 参数 | 说明 | 类型 | 默认值 |
|---|---|:---:|:---:|
| **repository** | 目标仓库，格式为 `owner/repo`。留空则使用运行此 workflow 的仓库。 | `string` | 空 |
| **branch** | 目标分支、tag 或 SHA。留空则使用目标仓库默认分支。 | `string` | 空 |
| **submodules** | Git submodule 拉取模式：`false` 禁用，`true` 仅拉取直接 submodule，`recursive` 递归拉取嵌套 submodule。 | choice: `false`, `true`, `recursive` | `recursive` |
| **module** | 目标模块：`auto` 自动探测唯一的主 Application 模块，`all` 构建所有识别到的 Application 模块，也可写 `manager`、`:manager` 或逗号分隔的显式列表。 | `string` | `auto` |
| **build_flavor** | build flavor 过滤器，支持逗号分隔。留空表示接受所有 flavor。匹配逻辑会规范化后做子串匹配。 | `string` | 空 |
| **build_type** | 构建产物选择器。 | choice: `debug`, `release`, `aab`, `all` | `debug` |
| **build_options** | 附加到 `gradle build` 和具体构建任务后的额外 Gradle 参数。支持 shell 风格引号或字符串组成的 JSON 数组。 | `string` | 空 |
| **signing** | 是否允许 release 签名构建。默认关闭；release/AAB 任务在未检测到完整签名配置时会使用 `-Punsigned`。debug 保留 Android/Gradle 默认测试签名，只在疑似签名失败时重试兜底。 | `boolean` | `false` |
| **pre_build_command** | Gradle 前置构建命令。可用 `auto`、`none`、`skip` 或自定义 shell 命令。 | `string` | `auto` |
| **ci_compat_command** | 在临时源码检出目录执行的 Bash 兼容命令，可用于改写源码/Gradle 配置以适配 CI，不会提交回目标仓库；在每个 test/build job 中、Rust target 探测与 pre-build 之前执行。 | `string` | 空 |
| **go_version** | 当前置构建需要 Go 时传给 `actions/setup-go` 的 Go 版本。 | `string` | `stable` |
| **build_test** | 是否在 build matrix 前单独运行 `gradle build`。 | `boolean` | `false` |
| **upload_release** | 构建成功后是否发布 GitHub Release。 | `boolean` | `false` |
| **os_version** | test/build job 使用的 runner 镜像。`setup-matrix` 和 `release` 固定使用 `ubuntu-latest`。 | choice: `ubuntu-latest`, `ubuntu-24.04`, `ubuntu-22.04`, `macos-latest`, `macos-26`, `macos-15`, `macos-26-intel`, `macos-15-intel`, `windows-latest`, `windows-2025`, `windows-2022` | `ubuntu-latest` |
| **jdk_version** | JDK 版本。`auto` 会根据识别到的 AGP 和 Gradle 选择兼容版本，也可以手动指定。 | choice: `auto`, `8`, `11`, `17`, `21`, `25`, `26`, `27` | `auto` |
| **ndk_version** | Android NDK alias。 | choice: `r29`, `r28c`, `r27d`, `r26d`, `r25c`, `r24`, `r23c`, `r22b`, `r21e`, `r20b` | `auto` |
| **gradle_version** | `auto` 优先采用 Wrapper 声明的版本；没有 Wrapper 时根据 AGP 兼容表选择；两者都无法识别时使用默认 `8.14.3`。手动选择只作用于无 Wrapper 声明的情况。 | choice: `auto`, `2.10`, `2.14.1`, `3.3`, `3.5`, `4.1`, `4.10.3`, `5.6.4`, `6.9.4`, `7.0`, `7.6.4`, `8.0`, `8.2`, `8.4`, `8.6`, `8.7`, `8.9`, `8.11.1`, `8.14.3`, `9.1.0`, `9.4.0`, `9.6.0`, `9.8.2` | `auto` |

## Runner 行为

`os_version` 只控制 `test` 和 `build` jobs。轻量的 `setup-matrix` job 和最终的 `release` job 始终运行在 `ubuntu-latest`，以保持模块探测和发布流程稳定。

可选 runner label 包括 Linux x64、macOS（Apple Silicon / Intel）和 Windows x64 runner：

| Runner label | 平台 / 架构 | 建议用途 |
|---|---|---|
| `ubuntu-latest` | Linux x64，GitHub 当前稳定 Ubuntu 镜像 | 默认 Android 构建。 |
| `ubuntu-24.04` | Linux x64，固定 Ubuntu 24.04 | 可复现的 Linux x64 构建。 |
| `ubuntu-22.04` | Linux x64，固定 Ubuntu 22.04 | 兼容较旧工具链。 |
| `macos-latest` | macOS arm64，GitHub 当前稳定 macOS 镜像 | 不固定版本的 macOS 构建验证。 |
| `macos-26` | macOS arm64，固定 macOS 26 | 可复现的 Apple Silicon 构建。 |
| `macos-15` | macOS arm64，固定 macOS 15 | 需要 macOS 15 的 Apple Silicon 构建。 |
| `macos-26-intel` | macOS Intel x86_64，固定 macOS 26 | x86_64 macOS 构建。 |
| `macos-15-intel` | macOS Intel x86_64，固定 macOS 15 | 使用较旧 macOS 15 镜像的 x86_64 macOS 构建。 |
| `windows-latest` | Windows Server 2025 x64，GitHub 当前稳定 Windows 镜像 | Windows 原生工具链验证。 |
| `windows-2025` | Windows Server 2025 x64 | 固定 Windows Server 2025 构建环境。 |
| `windows-2022` | Windows Server 2022 x64 | 需要较旧 Windows 构建环境。 |

共享准备 action 会在每个需要 Android 工具链的 job 中设置 JDK 和 Android SDK 命令行工具，并安装、校验请求的 NDK：稳定版使用 Google SDK Manager，已登记的预览版使用带固定校验和的官方发布归档。`setup-matrix` 调用时使用 `run_prebuild=false`；`test` 和 `build` 调用时使用 `run_prebuild=true`，因此还会解析、缓存并执行 pre-build 步骤。 在 `test` 和 `build` 中还会扫描 Cargo 项目及 Gradle/Cargo 配置，按显式 Rust target 或 Android ABI filters 安装对应 Rust 标准库 target；不会无条件安装全部 ABI。安装状态、Cargo manifest、target 和失败原因会写入 Job Summary。

NDK 校验 helper 会探测宿主 OS，并检查对应的 NDK 工具链目录：Linux 使用 `linux-x86_64`，macOS 使用 `darwin-x86_64`，Windows 使用 `windows-x86_64`。Windows 通过 Git Bash 调用 `sdkmanager.bat`，校验 `llvm-strip.exe`，并将 SDK/NDK 路径转换成供 Windows 原生 Gradle 进程使用的路径。NDK 版本默认使用 `auto`：`.github/scripts/android-ci/resolve-ndk.py` 会读取目标项目 Gradle 中的 `ndkVersion` 声明（Groovy/Kotlin DSL、常见根项目变量、Gradle properties 和 Version Catalog 引用），再分别解析 SDK 安装目录的基础 revision 和 `source.properties` 中的包 revision。项目未声明时回退到 `r27d`；声明无法解析或存在冲突时会明确失败，不会静默安装错误版本。手动选择的 NDK 优先级最高，会覆盖项目检测。稳定版通过 `sdkmanager` 安装；`.github/scripts/android-ci/ndk_versions.py` 中登记的预览版则从 Google 官方 NDK 发布归档下载，并按官方公布的 SHA-1 校验后解压到基础 revision 对应的目录。例如，Gradle 中的 `29.0.13113456` 对应 `Pkg.Revision=29.0.13113456-beta1`；Linux 使用 `dl.google.com` 提供的官方 ZIP，但 SDK 安装目录仍为 `ndk/29.0.13113456`。在导出 `ANDROID_NDK_HOME` / `ANDROID_NDK_ROOT` 前，会同时验证 `Pkg.BaseRevision`、`Pkg.Revision` 和宿主平台对应的 LLVM 工具链二进制。Toolchain Tests 会真实下载 beta 归档，并验证校验和、解压结果、版本元数据和工具链文件。

pre-build 缓存 key 包含 `runner.os`、`runner.arch`、仓库名、源码 SHA、请求的 NDK、Go 版本，以及运行时对 `run`、`buildScript`、`libcore` 目录计算出的 SHA256。这样不会在 composite action 中使用 `hashFiles(...)`，也避免 macOS Intel、macOS arm64 和 Linux 运行复用不兼容缓存。


## Gradle 与 JDK 兼容性

workflow 会在执行 Gradle 前自动解析 Android 工具链：

1. 项目已有 `gradlew` 和 `gradle-wrapper.properties` 时，优先遵循项目声明；如果缺少 `gradlew`，但 properties 存在，则安装其中声明的 Gradle 版本作为 CLI，而不是直接跳到最新版。
2. 没有 Wrapper 版本声明时，会从 buildscript classpath、plugins DSL、Gradle properties/变量以及 `gradle/*.versions.toml` 版本目录识别 AGP，并按 Android 官方兼容表选择最低所需 Gradle。
3. AGP 和 Wrapper 都无法识别时，`gradle_version=auto` 使用内置默认版本 `8.14.3`。手动选择 `gradle_version` 只覆盖无 Wrapper 声明时的回退版本，不会改写项目 Wrapper。
4. `jdk_version=auto` 会综合所选 Gradle 的运行时 Java 范围、AGP 的最低 JDK 要求，以及项目声明的 `sourceCompatibility` / `targetCompatibility`、Java `toolchain` 和 Kotlin `jvmToolchain` 等编译要求选择 JDK。若这些要求与 Gradle 可运行的 JDK 范围没有交集，会在构建前明确失败；手动指定不兼容版本时会输出警告。
5. 检测状态分为 `detected`、`unknown` 和 `not-present`。如果 `gradlew` 存在但无法读取 Wrapper 的 Gradle 版本，自动 JDK 选择会失败并要求手动指定 `jdk_version`；也可以手动指定 `gradle_version`，绕过未知 Wrapper 改用 CLI。
6. 如果 AGP 与 Wrapper 版本均未知，工具链兼容状态不会标记为 verified；未知值不会参与版本比较。

内置 Gradle 回退菜单覆盖 Gradle 2.x 至 9.x 的代表版本：`2.10`、`2.14.1`、`3.3`、`3.5`、`4.1`、`4.10.3`、`5.6.4`、`6.9.4`、`7.0`、`7.6.4`、`8.0`、`8.2`、`8.4`、`8.6`、`8.7`、`8.9`、`8.11.1`、`8.14.3`、`9.1.0`、`9.4.0`、`9.6.0`、`9.8.2`。AGP 自动检测也可能选择菜单之外的精确最低版本。

低于 6.0 的 Gradle 会走旧版发行包安装和缓存流程，避免依赖现代 Gradle 初始化脚本。workflow 不会改写或生成目标仓库的 Wrapper 文件。

## Workflow 流程图与摘要

Actions 可视化流程图的 job 名称也会携带必要上下文：setup 节点显示目标仓库和模块过滤条件；Test/Build 节点显示实际解析出的 AGP、Gradle 与 JDK 版本；Build 节点还显示模块和具体任务。GitHub Job Summary 会在解析输入与构建 matrix 前先写入 `Android module detection`，展示请求模式、全部 Gradle subprojects、Application 候选、最终选择、判断依据及相关 tasks；即使模块探测失败，这部分诊断也会保留。随后再生成 Mermaid 工具链流程图、完整输入和 matrix 表格。 Android Rust target 准备也会独立写入摘要，展示安装的标准库和 target 状态。

## build_type 行为

| `build_type` | 匹配的 Gradle tasks | 产物 |
|---|---|---|
| `debug` | `assemble*Debug` | APK |
| `release` | `assemble*Release` | APK |
| `aab` | `bundle*Release` | AAB |
| `all` | `assemble*Debug`、`assemble*Release`、`bundle*Release` | APK 和 AAB |

说明：

- AAB 只构建 release AAB。
- `install*` task 只用于辅助判断模块是否为可安装 Application 模块，不会被直接构建。
- 多维 flavor 会体现在 Gradle task 的 flavor 部分，例如 `assembleFreeGoogleRelease` 的 flavor 是 `FreeGoogle`。

## 模块与 flavor 行为

### 模块

- 模块名会规范化为 Gradle path 格式，例如 `app` 会变成 `:app`。
- `module=auto`（默认）会扫描全部 Gradle subprojects，通过 `install*` / 非 AAR 的 `bundle*` task 识别可安装的 Android Application 模块；只有一个候选时就选择它，不要求模块名为 `app`，例如唯一候选为 `:manager` 时会自动选择 `:manager`。
- 如果自动探测到多个 Application 候选，不会按名称猜测主模块，而是失败并列出全部候选；此时可显式指定模块，或用 `module=all` 构建所有候选。
- 显式填写模块时（支持逗号分隔和 Gradle path），每个请求的模块都必须存在于 `./gradlew projects` 输出中，并暴露可安装 Application task。
- 模块探测结果会写入 Job Summary，包括请求模式、全部 subproject、Application 候选、最终选择、判断依据和识别到的相关 tasks；探测失败时也会先写入失败原因和已获得的候选信息。

### Flavors

- `build_flavor` 支持逗号分隔，例如 `free,paid`。
- flavor 匹配会先转小写并移除非字母数字字符。
- 当过滤词出现在规范化后的 Gradle flavor 名中时即认为匹配。
- 如果没有任何 variant 同时匹配 module、flavor 和 build type，workflow 会快速失败并打印可用 tasks。


## build_options 行为

`build_options` 会在 `setup-matrix` 中统一规范化一次，并以 JSON 数组形式传给 test/build jobs。这样可以在 matrix 开始前暴露引号错误，也避免每个 job 重新用不同方式解析原始输入。同一个规范化后的 JSON 数组也会传给签名和 unsigned 参数 helper，保证所有 job 基于同一份解析结果做决策。

支持两种格式：

```text
--info --scan '-Pchannel=free beta'
["--info", "--scan", "-Pchannel=free beta"]
```

shell 风格格式使用 POSIX shell-like 解析，因此带空格的 quoted value 会被保留。空参数和包含换行的参数会被拒绝。

## 签名行为

`signing` 默认是 `false`。workflow 不再在 `setup-matrix` 阶段把 `-Punsigned` 全局塞进所有 Gradle 参数，而是在真正执行 Gradle 时只对 release/AAB 或 `build`、`assemble`、`bundle` 这类可能包含 release 的聚合任务追加。debug 任务默认继续使用 Android/Gradle 自带的 debug keystore 测试签名。有效 unsigned 处理集中在 `.github/scripts/android-ci/unsigned_gradle_options.py`，因此 `resolve-signing.py` 和 `run-gradle.sh` 对显式 `-Punsigned`、`-Punsigned=true`、`-Punsigned=false` 使用同一套规则。

当 `signing=true` 时，workflow 会在 `setup-matrix` 阶段检查目标仓库和当前 workflow 仓库的 GitHub Secrets/Variables 是否存在完整签名配置。只有检测到完整配置时才保持签名模式；如果没有检测到完整配置，即使目标仓库的 `build.gradle` / `build.gradle.kts` 声明了 `signingConfig`，release/AAB 和聚合任务也会回退并追加 `-Punsigned`，避免因缺少 keystore、alias 或密码而失败。非 release 任务不会一开始就被覆盖；如果执行失败且日志疑似签名问题，会自动带 `-Punsigned` 重试一次作为兜底。

检测来源包括：

- 目标仓库中的 `keystore.properties`、`key.properties`、`signing.properties`、`release.properties`、`gradle.properties`、keystore 文件，以及 Gradle 文件中的签名声明。
- `build_options` 中完整的 `-Pandroid.injected.signing.*` 或常见 signing 属性。
- workflow 仓库的 Secrets/Variables，支持常见组合，例如 `SIGNING_KEYSTORE_BASE64` + `SIGNING_STORE_PASSWORD` + `SIGNING_KEY_ALIAS` + `SIGNING_KEY_PASSWORD`、`KEYSTORE_BASE64` + `KEYSTORE_PASSWORD` + `KEY_ALIAS` + `KEY_PASSWORD`、`RELEASE_KEYSTORE_BASE64` + `RELEASE_STORE_PASSWORD` + `RELEASE_KEY_ALIAS` + `RELEASE_KEY_PASSWORD`、`ANDROID_INJECTED_SIGNING_*` 等。

检测日志和 step summary 只输出变量名/来源，不输出 secret 值。

## 前置构建命令

## CI 兼容命令

`ci_compat_command` 用于处理目标项目自身的 CI 兼容性问题，不需要修改或推送上游源码。命令以 Bash 执行，工作目录为目标项目的临时 checkout；启用 `build_test` 时，test 和每个 build job 都会各自执行一次，因此补丁需要能够独立、重复运行。

例如，为避免项目自定义 `PAGE_SIZE` 与 Android NDK 系统头文件宏冲突，可以在 CI 临时源码中调整项目常量名及其引用：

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

这只是一次性构建修补示例；正式修复仍应进入目标项目本身。`ci_compat_command` 当前是一个统一的构建前命令，不提供按内部步骤插入 pre/post 命令的能力；步骤级插入机制留待后续设计。自定义命令会执行任意 Bash 脚本，只应允许可信维护者触发。


`pre_build_command` 会由共享的 `.github/scripts/android-ci/resolve-prebuild.py` helper 在 test job 和每个 build matrix job 中分别解析。

| 值 | 行为 |
|---|---|
| 空 / `none` / `skip` | 不运行前置构建命令。 |
| `auto` | 如果同时存在 `./run` 和 `libcore/build.sh`，执行 `./run lib core`；否则不做任何事。 |
| 其他值 | 使用 `bash -eo pipefail -c` 执行该 shell 命令。 |

当 auto 模式检测到 NekoBox 风格 `libcore` 构建时：

- 使用请求的 `go_version` 安装 Go。
- 将 `app/libs/libcore.aar` 作为预期输出和缓存路径。
- 如果存在 `./run`、`libcore/*.sh`、`buildScript/*.sh`，会尝试加可执行权限。
- 如果缓存产物已存在，会跳过前置构建命令。
- 如果命令执行完成但预期产物不存在，job 会失败。

对于自定义命令，当命令文本包含 `go`、`gomobile` 或 `./run lib core` 时，会安装 Go。pre-build 缓存 key 由 composite action 在运行时基于 `run`、`buildScript`、`libcore` 下的实际文件计算，不再依赖 workflow 层的 `hashFiles(...)` 表达式。

> 安全提示：自定义 `pre_build_command` 是任意 shell 命令。只应允许可信维护者使用自定义命令触发此 workflow。

## 测试 job

当 `build_test=true` 时，workflow 会在 build matrix 前运行独立的 `test` job：

```bash
./gradlew build   # 项目存在 Wrapper 时
gradle build      # 缺少 ./gradlew 时自动回退
```

测试 job 会 checkout `setup-matrix` 已解析出的精确源码 SHA，设置 JDK/NDK，可选运行同样的前置构建流程，然后运行完整 Gradle build。

## 构建产物

每个 build matrix entry 会运行一个 Gradle task：

```bash
./gradlew <module>:<gradle_task> --no-daemon --stacktrace <按任务解析后的 Gradle options>
# 缺少 ./gradlew 时会使用 gradle 执行相同参数
```

产物从对应模块目录上传：

```text
<module_dir>/build/outputs/**/*.apk
<module_dir>/build/outputs/**/*.aab
```

artifact 名称包含：

```text
<repository-name>-<module>-<flavor>-<debug|release|aab>-<UTC timestamp>
```

如果 variant 没有 flavor，名称中会省略 flavor 部分。

## Release 行为

`upload_release=false` 时只上传 workflow artifacts。

`upload_release=true` 时，会在全部 build matrix job 成功后创建或更新 GitHub Release：

- Release 仓库：运行此 workflow 的仓库。
- Tag：`v<version_name>`。
- Release 名称：`<repository_name> v<version_name>`。
- Release 文件：匹配 `<repository_name>-*` 的已下载构建 artifacts。

release job 使用 `contents: write`；其他 job 使用只读 contents 权限。

## Workflow summary

workflow 会把解析后的输入汇总成一个 `WORKFLOW_INPUTS_JSON` 对象传给 `.github/scripts/android-ci/print-workflow-inputs.py`。脚本用这一份对象同时渲染 GitHub step summary 和控制台报告，并追加解析出的 NDK revision、`ANDROID_NDK_HOME` 等动态字段。这样不需要分别维护 env 字段列表、Markdown 表格和 console print 字段列表。

summary 包含：

- 解析后的 repository 和 repository name。
- branch 输入值和解析后的 branch/ref。
- Source SHA。
- module、flavor、build type、原始 build options、基础 Gradle options、按任务签名决策、unsigned scope、pre-build command 和 Go 版本。
- build/test/release 选项。
- Runner label、JDK、请求的 NDK、解析出的 NDK revision、`ANDROID_NDK_HOME`、Gradle CLI 兜底版本和 submodule 模式。
- version name。
- 最终 build matrix：module、flavor、build type、artifact type、Gradle task 和 artifact name。

## 示例

### 1. 自动探测并构建当前仓库的主 Application 模块

```yaml
repository: ""
branch: ""
module: auto
build_type: debug
signing: false
```

当且仅当探测到一个可安装 Application 模块时，自动选择该模块；即使它命名为 `:manager` 或其他名称也可以。

### 2. 构建其他仓库的 release AAB

```yaml
repository: some-owner/some-repo
branch: main
module: app
build_type: aab
signing: true
upload_release: true
```

### 3. 构建多个模块与多个 flavor

```yaml
module: app,store
build_flavor: free,paid
build_type: all
```

### 4. 自动运行 NekoBox 风格前置构建

```yaml
module: app
build_type: release
pre_build_command: auto
go_version: stable
```

### 5. 运行自定义前置构建命令

```yaml
module: app
build_type: release
pre_build_command: ./scripts/prepare-native-libs.sh
```

## 从其他 CI 触发

使用 GitHub 的 `workflow_dispatch` API。

请求：

```bash
POST /repos/{owner}/{repo}/actions/workflows/android.yml/dispatches
```

请求体示例：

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

认证方式可以使用：

- GitHub Personal Access Token
- GitHub App token
- 其他有权限在 workflow 仓库中 dispatch workflow 的 token

如果目标仓库或递归 submodules 是私有的，请添加名为 `CHECKOUT_TOKEN` 的 repository secret，并赋予其读取目标仓库和 submodules 的权限。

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

## 常见失败原因

- 目标仓库不存在或无权限访问。
- 目标分支、tag 或 SHA 不存在。
- 私有仓库或 submodule 需要具备目标仓库及所有私有 submodule 读取权限的 `CHECKOUT_TOKEN`。
- submodule 仍未初始化或指向不存在的 commit；检查 `.gitmodules` URL 及 `CHECKOUT_TOKEN` 权限。
- AGP 声明方式较特殊或无法识别时，可以手动指定 `gradle_version` 和/或 `jdk_version`。
- 模块名拼写错误，或模块不存在于 Gradle 的 `projects` 输出中.
- 请求的模块不是可安装 Android Application 模块。
- 请求的 flavor/build type 组合不存在。
- `build_options` 引号 / JSON 语法无效，或包含 Gradle 无法识别的参数。
- 勾选 `signing=true` 但签名变量/仓库配置不完整；workflow 会对 release/AAB/聚合任务自动回退到 `-Punsigned`，但目标项目本身也需要支持该 unsigned 属性。
- 自定义 `pre_build_command` 执行失败。
- auto 前置构建模式执行后未生成 `app/libs/libcore.aar`。
- 请求的 NDK 无法从对应的 SDK Manager 包或已登记的官方预览版归档下载、归档校验和不匹配、宿主系统对应的工具链缺失，或最终校验失败。

## 开源许可

[MIT License](./LICENSE)

    Copyright (c) 2026 shiguobaona

    特此授予任何获得本软件及相关文档文件（“软件”）副本的人，不受限制地使用、复制、修改、合并、发布、分发、再许可和/或销售本软件副本的权利，但须在软件的所有副本或实质部分中包含上述版权声明和本许可声明。

    本软件按“原样”提供，不提供任何形式的明示或默示保证，包括但不限于适销性、特定用途适用性和非侵权性保证。
