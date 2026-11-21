import zipfile
import os
import pathlib
import utils
import tempfile
import importlib
import sys

def path_loader(path:str):
    root = utils.global_path_root()
    return root.joinpath("plugins",path)

def sniff_plugins():
    os.makedirs(path_loader(""), exist_ok=True)
    packages = []
    for _,__,names in os.walk(path_loader(".")):
        for pack in names:
            if not pack.endswith(".zip"):
                continue
            packages.append(pack)
    return packages

def validate_package(name:str):
    path = path_loader(name)
    package = zipfile.ZipFile(path)
    # structure / metadata / plugin structure
    total = [False,False,False]
    #插件包结构检查
    TEMPLATE = {"file":["metadata.txt","plugin.py","icon.png","requirements.txt"],"folder":["payloads"]}
    check = [False,False]
    match_count = [len(TEMPLATE["file"]),len(TEMPLATE["folder"])]
    current = [0,0]
    for item in package.namelist():
        if item in TEMPLATE["file"]:
            current[0] += 1
        if item.strip("/") in TEMPLATE["folder"]:
            current[1] += 1
    if current[0] == match_count[0]:
        check[0] = True
    if current[1] == match_count[1]:
        check[1] = True
    if all(check):
        total[0] = True
    #解压检查
    with tempfile.TemporaryDirectory(prefix="FSPackage_check_") as dir:
        package.extractall(dir)
        #元数据格式检查
        METADATAS = {
        "meta_version":1,
        "title":"",
        "description":"",
        "authors":[],
        "sha256":"",
        "version":0.1
        }
        with open(os.path.join(dir,name,"metadata.txt"),"r",encoding="utf-8") as f:
            metas = f.readlines()
        keys = []
        values = []
        for line in metas:
            kv = line.split(":")
            keys.append(kv[0])
            values.append(kv[1])
        if list(METADATAS.keys()) in keys:
            total[1] = True
        #插件本体结构检查
        sys.path.append(dir)
        #昏倒（效率太低了

    



