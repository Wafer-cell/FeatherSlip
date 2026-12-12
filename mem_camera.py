import PIL
import pathlib
import utils
import os
import cv2
import cv2_enumerate_cameras
import datetime

date = datetime.date.today().isoformat()
if utils.rel2abs_convertor(f"./notebook/album/{date}").exists():
    pass
else:
    utils.rel2abs_convertor(f"./notebook/album/{date}").mkdir(parents=True,exist_ok=True)
    pass

def save_local(path:str|pathlib.Path,name:str):
    success = False
    if pathlib.Path(path).exists():
        try:
            with open(pathlib.Path(path),"rb") as f:
                data = f.read()
        except Exception as e:
            msg = f"打开文件时出错: {e}"
            return (success,msg)
        try:
            with open(utils.rel2abs_convertor(f"./notebook/album/{date}/{name}"),"wb") as f:
                f.write(data)
        except Exception as e:
            msg = f"写入文件时出错: {e}"
            return (success,msg)
        msg = f"{name} 读取并写入成功"
        success = True
        return (success,msg)

    else:
        msg = f"{path} 文件不存在"
        return (success,msg)

def get_cameras():
    result = []
    for camera_info in cv2_enumerate_cameras.enumerate_cameras():
        result.append(f"索引: {camera_info.index}, 名称: {camera_info.name}, 后端: {camera_info.backend}")
    return result

def save_camera(index:int,backend:int,name:str) -> tuple[bool,str]:
    cap = cv2.VideoCapture(index,backend)
    success = False
    msg = ""
    if cap.isOpened():
        ret,img = cap.read()
        if ret:
            if cv2.imwrite(utils.rel2abs_convertor(f"./notebook/album/{date}/{name}"),img):
                msg = f"{name} 写入完成"
                success = True
                return (success,msg)
            else:
                msg = f"已捕获摄像头画面, 但 {name} 写入失败"
                return (success,msg)
        else:
            msg = f"无法读取摄像头索引: {index}"
            return (success,msg)
    else:
        msg = f"无法打开摄像头(也许没连上?)索引: {index}"
        return (success,msg)


