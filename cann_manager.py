#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Ascend CANN Environment Manager (ACEM)
--------------------------------------
一个用于管理 Huawei Ascend CANN 环境的命令行工具。
功能包括：Toolkit安装、子包安装、环境查看、子包卸载、环境删除、环境切换/刷新。

【使用说明】
本工具不包含下载功能。在使用前，请确保您已将安装包手动下载并放置在以下目录：
1. Toolkit 包 (文件名含 toolkit): 放置于 /mnt/workspace/gitCode/download-cann/toolkit/
2. 其他子包 (如 kernels, nnal 等): 放置于 /mnt/workspace/gitCode/download-cann/run/

运行环境: Ubuntu 22.04 (WSL2)
依赖: python3 (标准库即可，无需 pip install requests)
"""

import os
import sys
import json
import shutil
import glob
import re
import subprocess
import datetime
import stat

# --- 配置常量 ---
# 动态获取当前用户HOME目录
CURRENT_HOME = os.environ.get('HOME', os.path.expanduser('~'))
CURRENT_USER = os.environ.get('USER', subprocess.check_output('whoami', shell=True).decode().strip())

# 检测环境类型并设置默认路径
if os.path.exists("/mnt/workspace/gitCode"):
    # WebIDE 环境
    DEFAULT_DOWNLOAD_DIR = "/mnt/workspace/gitCode/download-cann"
    DEFAULT_INSTALL_BASE_DIR = "/mnt/workspace/gitCode/install-cann"
else:
    # 本地环境
    DEFAULT_DOWNLOAD_DIR = os.path.join(CURRENT_HOME, "open-cann", "download-cann")
    DEFAULT_INSTALL_BASE_DIR = os.path.join(CURRENT_HOME, "open-cann", "install-cann")

# 动态获取配置文件路径（基于脚本实际位置）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CANN_SETUP_DIR = os.path.dirname(SCRIPT_DIR)
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config", "cann_paths.conf")

# 读取配置文件（如果存在）
DOWNLOAD_DIR = DEFAULT_DOWNLOAD_DIR
INSTALL_BASE_DIR = DEFAULT_INSTALL_BASE_DIR
if os.path.exists(CONFIG_FILE):
    with open(CONFIG_FILE, 'r') as f:
        for line in f:
            line = line.strip()
            if line.startswith('CANN_DOWNLOAD_DIR='):
                DOWNLOAD_DIR = line.split('=', 1)[1].strip('"')
            elif line.startswith('CANN_INSTALL_DIR='):
                INSTALL_BASE_DIR = line.split('=', 1)[1].strip('"')

BASE_DIR = "/home/cann"
TOOLKIT_DIR = os.path.join(DOWNLOAD_DIR, "toolkit")
RUN_DIR = os.path.join(DOWNLOAD_DIR, "run")

# --- 辅助函数 ---

def ensure_dirs():
    """确保基础目录结构存在"""
    for d in [DOWNLOAD_DIR, TOOLKIT_DIR, RUN_DIR, INSTALL_BASE_DIR]:
        if not os.path.exists(d):
            try:
                os.makedirs(d, exist_ok=True)
                print(f"[Init] Created directory: {d}")
            except PermissionError:
                print(f"[Error] Permission denied creating {d}. Please run with appropriate permissions (e.g., sudo).")
                sys.exit(1)

def get_current_env_name():
    """尝试通过环境变量推断当前激活的 CANN 环境"""
    ascend_home = os.environ.get("ASCEND_HOME_PATH") or os.environ.get("ASCEND_TOOLKIT_HOME")
    if ascend_home:
        abs_home = os.path.abspath(ascend_home)
        abs_base = os.path.abspath(INSTALL_BASE_DIR)
        if abs_home.startswith(abs_base):
            rel = os.path.relpath(abs_home, abs_base)
            return rel.split(os.sep)[0]
    return None

def parse_version_from_filename(filename):
    """从文件名中提取版本号"""
    match = re.search(r'(\d+\.\d+\.[A-Za-z0-9\._]+)', filename)
    if match:
        return match.group(1)
    return "unknown_version"

def run_cmd(cmd, check=True):
    """执行 Shell 命令并实时打印输出"""
    print(f"[Exec] {cmd}")
    try:
        # 使用当前环境变量，并确保使用bash
        env = os.environ.copy()
        # 添加可能需要的环境变量
        env['PATH'] = os.environ.get('PATH', '')
        env['HOME'] = os.environ.get('HOME', CURRENT_HOME)
        env['USER'] = os.environ.get('USER', CURRENT_USER)
        env['SHELL'] = '/bin/bash'
        
        process = subprocess.Popen(
            cmd, 
            shell=True, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.STDOUT, 
            text=True,
            env=env,
            executable='/bin/bash'
        )
        while True:
            output = process.stdout.readline()
            if output == '' and process.poll() is not None:
                break
            if output:
                print(output.strip())
        rc = process.poll()
        if check and rc != 0:
            raise subprocess.CalledProcessError(rc, cmd)
        return rc
    except Exception as e:
        print(f"[Error] Command failed: {e}")
        return -1

def activate_env_shell(env_path):
    """
    启动一个新的子 Shell，并在其中加载指定环境的 set_env.sh。
    这是在 Python 脚本中让“环境变量生效”并让用户继续操作的最佳方式。
    """
    # 按照 CANN 目录结构，set_env.sh 通常位于 ascend-toolkit 目录下
    script_path = os.path.join(env_path, "ascend-toolkit", "set_env.sh")
    
    # 防御性检查：如果 ascend-toolkit 下没有，尝试直接在根目录下找（旧版本或异构结构）
    if not os.path.exists(script_path):
        script_path = os.path.join(env_path, "set_env.sh")

    if not os.path.exists(script_path):
        print(f"[Error] Environment script not found at: {script_path}")
        return

    print("\n" + "="*60)
    print(f"ACTIVATING ENVIRONMENT: {os.path.basename(env_path)}")
    print(f"Source Script: {script_path}")
    print("="*60)
    print("[Info] Starting a new Bash shell with the environment loaded.")
    print("[Info] Type 'exit' to quit this environment and return to the tool.")
    print("-" * 60)

    # 构造命令：先 source 脚本，然后启动 bash
    # 使用 --rcfile 或简单的 && bash 技巧。
    # 这里使用 'source ... && bash' 模式，它会继承当前 shell 的环境并叠加新变量
    try:
        subprocess.run(f"source '{script_path}' && bash", shell=True, executable="/bin/bash")
        print("\n[Info] Exited environment shell.")
    except Exception as e:
        print(f"[Error] Failed to spawn shell: {e}")

# --- 核心逻辑类 ---

class EnvManager:
    def __init__(self, env_path):
        self.env_path = env_path
        self.meta_file = os.path.join(env_path, "env_meta.json")
        self.meta_data = self._load_meta()

    def _load_meta(self):
        if os.path.exists(self.meta_file):
            try:
                with open(self.meta_file, 'r') as f:
                    return json.load(f)
            except:
                pass
        return {"created_at": str(datetime.datetime.now()), "packages": []}

    def _save_meta(self):
        with open(self.meta_file, 'w') as f:
            json.dump(self.meta_data, f, indent=4)

    def add_package(self, filename, filepath, component_type):
        """记录安装包信息"""
        record = {
            "filename": filename,
            "filepath": filepath,
            "type": component_type,
            "installed_at": str(datetime.datetime.now()),
            "version": parse_version_from_filename(filename)
        }
        self.meta_data["packages"].append(record)
        self._save_meta()

    def remove_package_record(self, filename):
        self.meta_data["packages"] = [p for p in self.meta_data["packages"] if p["filename"] != filename]
        self._save_meta()

    def get_installed_packages(self):
        return self.meta_data.get("packages", [])

class CANNTool:
    def __init__(self):
        ensure_dirs()
    
    # --- 功能 1: Toolkit 安装 ---
    def mode_install_toolkit(self):
        print("\n=== Install Toolkit (Create Environment) ===")
        print(f"Scanning directory: {TOOLKIT_DIR}")
        
        run_files = glob.glob(os.path.join(TOOLKIT_DIR, "*.run"))
        if not run_files:
            print(f"[Warning] No toolkit packages (*.run) found in {TOOLKIT_DIR}.")
            print("Please manually download the toolkit package and place it there.")
            return

        print("\nAvailable Toolkits:")
        for idx, f in enumerate(run_files):
            print(f"{idx + 1}. {os.path.basename(f)}")
        
        try:
            sel = int(input("\nSelect toolkit to install (number): ")) - 1
            if not (0 <= sel < len(run_files)): return
            target_pkg = run_files[sel]
            
            pkg_name = os.path.basename(target_pkg)
            version = parse_version_from_filename(pkg_name)
            default_name = f"{version}_{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
            
            env_name = input(f"Enter environment name (default: {default_name}): ").strip()
            if not env_name: env_name = default_name
            
            install_path = os.path.join(INSTALL_BASE_DIR, env_name)
            
            if os.path.exists(install_path):
                print(f"[Warning] Environment {env_name} already exists.")
                if input("Continue? (y/n): ").lower() != 'y': return
            
            os.chmod(target_pkg, os.stat(target_pkg).st_mode | stat.S_IEXEC)
            
            cmd = f"echo y | {target_pkg} --install --force --install-path={install_path}"
            print(f"Installing to {install_path} (Auto-accepting license)...")
            
            if run_cmd(cmd) == 0:
                print(f"[Success] Installed environment: {env_name}")
                mgr = EnvManager(install_path)
                mgr.add_package(pkg_name, target_pkg, "Toolkit")
                
                # 功能新增：询问是否刷新环境
                ask = input("\nDo you want to refresh/activate this environment now? (y/n): ").strip().lower()
                if ask == 'y':
                    activate_env_shell(install_path)
            else:
                print("[Failed] Installation failed.")

        except ValueError:
            print("Invalid input.")

    # --- 功能 2: 子包安装 ---
    def mode_install_subpackage(self):
        print("\n=== Install Sub-package ===")
        print(f"Scanning directory: {RUN_DIR}")
        
        run_files = glob.glob(os.path.join(RUN_DIR, "*.run"))
        if not run_files:
            print(f"[Warning] No sub-packages (*.run) found in {RUN_DIR}.")
            return

        print("\nAvailable Sub-packages:")
        for idx, f in enumerate(run_files):
            print(f"{idx + 1}. {os.path.basename(f)}")
        
        try:
            sel_pkg = int(input("\nSelect package (number): ")) - 1
            if not (0 <= sel_pkg < len(run_files)): return
            target_pkg = run_files[sel_pkg]
        except ValueError: return

        envs = [d for d in os.listdir(INSTALL_BASE_DIR) if os.path.isdir(os.path.join(INSTALL_BASE_DIR, d))]
        if not envs:
            print("No environments found. Please install a Toolkit first.")
            return
        
        current_env = get_current_env_name()
        print("\nAvailable Environments:")
        for idx, env in enumerate(envs):
            mark = "(*Current)" if env == current_env else ""
            print(f"{idx + 1}. {env} {mark}")
        
        sel_env_input = input(f"\nSelect target environment (number, default {current_env or 'None'}): ").strip()
        
        target_env = None
        if not sel_env_input:
            if current_env and current_env in envs: target_env = current_env
            else: return
        else:
            try:
                target_env = envs[int(sel_env_input) - 1]
            except: return

        install_path = os.path.join(INSTALL_BASE_DIR, target_env)
        
        # 检查是否存在cann符号链接，如果存在则使用它作为安装路径
        cann_link_path = os.path.join(install_path, "cann")
        actual_install_path = install_path
        if os.path.islink(cann_link_path) or os.path.exists(cann_link_path):
            actual_install_path = cann_link_path
            print(f"[Info] Using CANN directory: {actual_install_path}")
        
        # 检查是否已安装相同版本
        version_info_path = os.path.join(actual_install_path, "share", "info", "asc-devkit", "version.info")
        installed_version = None
        if os.path.exists(version_info_path):
            try:
                with open(version_info_path, 'r') as f:
                    for line in f:
                        if line.startswith('version='):
                            installed_version = line.strip().split('=', 1)[1]
                            break
            except:
                pass
        
        pkg_version = parse_version_from_filename(os.path.basename(target_pkg))
        
        if installed_version and installed_version == pkg_version:
            print(f"[Info] Version {installed_version} is already installed.")
            choice = input("Do you want to reinstall? (y/n): ").strip().lower()
            if choice != 'y':
                print("[Info] Skipping installation.")
                return
        
        os.chmod(target_pkg, os.stat(target_pkg).st_mode | stat.S_IEXEC)
        
        cmd = f"echo y | {target_pkg} --full --install-path={actual_install_path}"
        print(f"Installing {os.path.basename(target_pkg)} into {target_env} (Auto-accepting license)...")
        
        if run_cmd(cmd) == 0:
            print("[Success] Package installed.")
            mgr = EnvManager(install_path)
            mgr.add_package(os.path.basename(target_pkg), target_pkg, "SubPackage")
            
            # 功能新增：询问是否刷新环境
            ask = input("\nDo you want to refresh/activate this environment now? (y/n): ").strip().lower()
            if ask == 'y':
                activate_env_shell(install_path)
        else:
            print("[Failed] Installation failed.")

    # --- 功能 3: 环境信息 (Enhanced) ---
    def mode_list_info(self):
        print("\n=== Environment Information ===")
        if not os.path.exists(INSTALL_BASE_DIR):
            print("No installation directory found.")
            return
        envs = [d for d in os.listdir(INSTALL_BASE_DIR) if os.path.isdir(os.path.join(INSTALL_BASE_DIR, d))]
        if not envs:
            print("No environments installed.")
            return

        # 获取当前激活环境名
        current_env_name = get_current_env_name()

        for env in envs:
            env_path = os.path.join(INSTALL_BASE_DIR, env)
            
            # 1. 明显的当前环境标记
            marker_suffix = ""
            if env == current_env_name:
                marker_suffix = "  <<< CURRENT ACTIVE ENV >>>"
            
            print(f"\n[Environment: {env}]{marker_suffix}")
            print(f"Path: {env_path}")
            
            mgr = EnvManager(env_path)
            pkgs = mgr.get_installed_packages()
            
            # 2. 提取并显示 Base Toolkit 包名
            toolkit_name = "Unknown (Manual install or not recorded)"
            for p in pkgs:
                if p.get('type') == 'Toolkit':
                    toolkit_name = p.get('filename')
                    break
            
            print(f"Base CANN Package: {toolkit_name}")

            if not pkgs:
                print("  No packages recorded.")
            else:
                print(f"  {'Type':<12} | {'Version':<15} | {'Installed At':<20} | {'Package Name'}")
                print("  " + "-"*80)
                for p in pkgs:
                    print(f"  {p.get('type','?'):<12} | {p.get('version','?'):<15} | {p.get('installed_at','')[:19]:<20} | {p.get('filename')}")

    # --- 功能 4: 删除子包 ---
    def mode_delete_subpackage(self):
        print("\n=== Delete Sub-package ===")
        if not os.path.exists(INSTALL_BASE_DIR): return
        envs = [d for d in os.listdir(INSTALL_BASE_DIR) if os.path.isdir(os.path.join(INSTALL_BASE_DIR, d))]
        if not envs: return
        for idx, env in enumerate(envs): print(f"{idx + 1}. {env}")
        try:
            e_idx = int(input("Select environment: ")) - 1
            if not (0 <= e_idx < len(envs)): return
            env_name = envs[e_idx]
        except: return

        env_path = os.path.join(INSTALL_BASE_DIR, env_name)
        mgr = EnvManager(env_path)
        pkgs = [p for p in mgr.get_installed_packages() if p['type'] == 'SubPackage']
        
        if not pkgs:
            print("No sub-packages recorded in this environment.")
            return

        for idx, p in enumerate(pkgs):
            print(f"{idx + 1}. {p['filename']}")
        
        try:
            p_idx = int(input("Select package to uninstall: ")) - 1
            if not (0 <= p_idx < len(pkgs)): return
            target = pkgs[p_idx]
        except: return

        print(f"Attempting to uninstall {target['filename']}...")
        find_cmd = f"find {env_path} -name uninstall.sh"
        try:
            scripts = subprocess.check_output(find_cmd, shell=True, text=True).strip().split('\n')
            scripts = [s for s in scripts if s]
            
            if not scripts:
                print("[Error] No uninstall.sh found.")
                return

            print("Found uninstall scripts:")
            for i, s in enumerate(scripts):
                print(f"{i+1}. {s}")
            
            s_sel = input("Select script to run (or Enter to cancel): ")
            if not s_sel: return
            
            script_to_run = scripts[int(s_sel)-1]
            cmd = f"bash {script_to_run}"
            
            if run_cmd(cmd) == 0:
                print("[Success] Uninstalled.")
                mgr.remove_package_record(target['filename'])
            else:
                print("[Failed] Uninstall script returned error.")
        except Exception as e:
            print(f"[Error] {e}")

    # --- 功能 5: 删除环境 ---
    def mode_delete_env(self):
        print("\n=== Delete Environment ===")
        if not os.path.exists(INSTALL_BASE_DIR): return
        envs = [d for d in os.listdir(INSTALL_BASE_DIR) if os.path.isdir(os.path.join(INSTALL_BASE_DIR, d))]
        if not envs:
            print("No environments to delete.")
            return

        for idx, env in enumerate(envs):
            print(f"{idx + 1}. {env}")
        
        try:
            sel = int(input("Select environment to DELETE (IRREVERSIBLE): ")) - 1
            if not (0 <= sel < len(envs)): return
            target_env = envs[sel]
        except: return

        confirm = input(f"Are you sure you want to delete '{target_env}'? (type 'DELETE'): ")
        if confirm != "DELETE": return

        env_path = os.path.join(INSTALL_BASE_DIR, target_env)
        print(f"Setting permissions (chmod -R 750) for {env_path}...")
        try:
            run_cmd(f"chmod -R 750 {env_path}")
            shutil.rmtree(env_path)
            print("[Success] Environment deleted.")
        except Exception as e:
            print(f"[Error] Deletion failed: {e}")

    # --- 功能 6: 设置环境 (Switch/Activate) ---
    def mode_set_env(self):
        print("\n=== Set Terminal Environment (Activate) ===")
        if not os.path.exists(INSTALL_BASE_DIR):
            print("No environments installed.")
            return
        
        envs = [d for d in os.listdir(INSTALL_BASE_DIR) if os.path.isdir(os.path.join(INSTALL_BASE_DIR, d))]
        if not envs:
            print("No environments found.")
            return

        current_env = get_current_env_name()
        print("\nAvailable Environments:")
        for idx, env in enumerate(envs):
            mark = "(*Current)" if env == current_env else ""
            print(f"{idx + 1}. {env} {mark}")
        
        try:
            sel = int(input("\nSelect environment to activate (number): ")) - 1
            if not (0 <= sel < len(envs)): return
            target_env_name = envs[sel]
            
            env_path = os.path.join(INSTALL_BASE_DIR, target_env_name)
            activate_env_shell(env_path)
            
        except ValueError:
            print("Invalid input.")

    # --- 主菜单 ---
    def main_menu(self):
        while True:
            print("\n" + "="*40)
            print("   Ascend CANN Manager (Local Mode)")
            print("="*40)
            print("1. Install Toolkit (Create Env)")
            print("2. Install Sub-package")
            print("3. Show Environment Info")
            print("4. Delete Sub-package")
            print("5. Delete Environment")
            print("6. Set Terminal Environment")
            print("0. Exit")
            
            choice = input("\nSelect option: ").strip()
            
            if choice == '1': self.mode_install_toolkit()
            elif choice == '2': self.mode_install_subpackage()
            elif choice == '3': self.mode_list_info()
            elif choice == '4': self.mode_delete_subpackage()
            elif choice == '5': self.mode_delete_env()
            elif choice == '6': self.mode_set_env()
            elif choice == '0': sys.exit(0)
            else: print("Invalid option.")

if __name__ == "__main__":
    tool = CANNTool()
    tool.main_menu()
