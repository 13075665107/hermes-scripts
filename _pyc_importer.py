"""
紧急恢复模块：从 .pyc 文件直接导入
当源码 .py 文件丢失或损坏时，自动从同目录的 .pyc 字节码加载
"""
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import os
from pathlib import Path

class PycImporter(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """自动从 .pyc 文件导入模块"""
    
    def __init__(self, base_path):
        self.base_path = Path(base_path).resolve()
    
    def find_spec(self, fullname, path, target=None):
        # 只处理当前目录下的模块
        if path is None:
            path = [str(self.base_path)]
        
        for p in path:
            p = Path(p)
            # 检查 .pyc 文件
            for pattern in [f"{fullname}.pyc", f"{fullname}/__init__.pyc"]:
                pyc_path = p / pattern
                if pyc_path.exists():
                    loader = importlib.machinery.SourcelessFileLoader(fullname, str(pyc_path))
                    return importlib.util.spec_from_loader(fullname, loader)
        return None


def install(base_path=None):
    """安装 pyc 导入钩子"""
    if base_path is None:
        base_path = os.getcwd()
    importer = PycImporter(base_path)
    sys.meta_path.insert(0, importer)
    return importer


if __name__ == '__main__':
    print("pyc importer ready — call install() to enable")
