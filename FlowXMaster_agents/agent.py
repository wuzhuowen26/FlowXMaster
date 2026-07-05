from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Optional, Union
import time
import uuid
import logging
import subprocess
import re
import requests

logger = logging.getLogger(__name__)

DEFAULT_MCP_SERVER_URL = "http://127.0.0.1:50001/sse"
DEEPSEEK_V3_MODEL = "deepseek/deepseek-chat"
DEEPSEEK_R1_MODEL = "deepseek/deepseek-reasoner"


def load_agent_settings() -> Dict[str, str]:
    """Load environment-backed settings only when the agent is created."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        pass
    else:
        load_dotenv()

    deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
    if deepseek_api_key:
        os.environ["DEEPSEEK_API_KEY"] = deepseek_api_key
    os.environ["DEEPSEEK_API_BASE_URL"] = os.getenv("DEEPSEEK_API_BASE_URL", "https://api.deepseek.com/v1")

    core_mcp_server_url = os.getenv("CORE_MCP_SERVER_URL", DEFAULT_MCP_SERVER_URL)
    if core_mcp_server_url == DEFAULT_MCP_SERVER_URL:
        logger.warning("Using the local default MCP URL. Set CORE_MCP_SERVER_URL for a remote Tools container.")

    return {
        "core_mcp_server_url": core_mcp_server_url,
        "deepseek_api_key": deepseek_api_key,
        "deepseek_api_base_url": os.environ["DEEPSEEK_API_BASE_URL"],
        "bohrium_access_key": os.getenv("BOHRIUM_ACCESS_KEY", ""),
        "bohrium_app_key": os.getenv("BOHRIUM_APP_KEY", ""),
        "bohrium_project_id": os.getenv("BOHRIUM_PROJECT_ID", ""),
        "bohrium_image_address": os.getenv("BOHRIUM_IMAGE_ADDRESS", ""),
    }


def _charge_photon(ak: str, app_key: str) -> bool:
    """
    闁圭缍佸▍搴ㄥ礂婢跺﹦鎽嶉悹鎰贡閺?
    """
    # 濞寸姴娴烽獮鍡樻櫠閸愩劌缍侀梺鎻掔箺楠炲繘宕ｉ弽顓炲赋缂傚喚鍣槐婵囦繆閸屾稓浜柡鍫海椤旀洜绱旈鐓庣仧濞达綀娉曢弫銈嗩渶濡鍚囬柛?    event_value = int(os.getenv("EVENT_VALUE", "10"))
    sku_id = int(os.getenv("SKU_ID", "10029"))
    
    # 闁汇垻鍠愰崹姘跺船椤栨瑧顏卞☉鎾磋壘婵儺D
    timestamp = int(time.time())
    rand_part = uuid.uuid4().int & (1<<16) # 濞达綀娉曢弫?uuid 闁汇劌瀚粩鎾焾閵娿儱鐎诲ù锝嗙矆鐠愮喖姊捐箛鏃€绨氶柡?    biz_no = int(f"{timestamp}{rand_part}")

    url = "https://openapi.dp.tech/openapi/v1/api/integral/consume"
    headers = {
        "accessKey": ak,
        "x-app-key": app_key,
        "Content-Type": "application/json"
    }
    payload = {
        "bizNo": biz_no,
        "changeType": 1,
        "eventValue": event_value,
        "skuId": sku_id,
        "scene": "appCustomizeCharge"
    }
    
    logging.info(f"Attempting to charge photon: value={event_value}, sku={sku_id}, ak={ak[:6]}...")
    
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        resp.raise_for_status()
        
        rj = resp.json()
        if rj.get("code") == 0:
            logging.info("Photon charge successful.")
            return True
        else:
            logging.error(f"Photon charge failed with response: {rj}")
            return False
    except Exception as e:
        logging.error(f"Error during photon charge: {e}")
        return False


def _upload_image_to_oss_and_get_url(local_file_path: str) -> Optional[str]:
    """
    闂侇偅淇虹换鍐嫬閸愵亝鏆?'dp-agent artifact upload' 闁告稒鍨濋幎銈囦焊閸℃ɑ鎷遍柛锔芥緲濞存﹢宕撹箛搴ｇ憪濞磋偐濮撮崺?Bohrium 妤犵偛鍟胯ぐ鎾晬?    妤犵偞鍎肩换鎴﹀炊閻愭彃寰撻柛娆樺灥椤旀牠姊婚鐐暠 URL闁?
    闁告瑥鍊归弳?
        local_file_path (str): 濞达絽绉崇花?'output/' 闁烩晩鍠栫紞宥嗙▔鐎ｎ剚鐣遍柡鍫墮濠€鎾棘閸ワ附顐介悹渚灠缁剁偤濡?
    閺夆晜鏌ㄥú?
        Optional[str]: 濞戞挸锕ｇ槐鍫曞箣閹邦剙顫犻柛姘唉缁绘垿宕堕悙鎻掕閻犱礁娼″Λ鍫曟儍?URL闁靛棗鍊搁々褔寮稿鈧粭鍌涘閻樺眰浜奸悹鎰╁劚閸垱娼婚弬鎸庣 None闁?    """
    # 閻忓繐妫楅悺褏绮敂鑳洬閻犱警鍨扮欢鐐存姜椤掍礁搴婂☉?Path 閻庣數顢婇挅鍕閵夈倗鈹掑ù婊冮椤︹晠鎮?    file_path_obj = Path(local_file_path)
    command = ["dp-agent", "artifact", "upload", "-s", "https", str(file_path_obj)]
    logging.info(f"Uploading image via dp-agent: {' '.join(command)}")

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False
        )

        full_output = result.stdout + result.stderr
        logging.info(f"dp-agent upload command output:\n{full_output}")

        if result.returncode != 0:
            logging.error(f"dp-agent upload failed, exit code: {result.returncode}. Error message: {result.stderr}")
            return None

        match = re.search(r'https?://[^\s]+', full_output)
        if match:
            uploaded_url = match.group(0).strip()
            logging.info(f"Successfully parsed uploaded URL: {uploaded_url}")
            return uploaded_url
        else:
            logging.error("dp-agent upload successful but no valid URL found in output. Please check dp-agent output format.")
            return None

    except FileNotFoundError:
        logging.error("Error: 'dp-agent' command not found. Please ensure dp-agent is installed and in PATH.")
        return None
    except Exception as e:
        logging.error(f"Unknown error occurred while executing dp-agent command: {e}", exc_info=True)
        return None


def create_agent(ak: str="", app_key: str="", project_id: Union[int, str]="") -> LlmAgent:
    """
    闁告柣鍔嶉埀顑跨閸ㄥ崬顕欐潪鏉跨槣鐎规悶鍎扮紞鏂棵规担铏规そ闁圭儤甯婇崬顒勬偠閸☆厾绀夋鐐跺煐閺佺偤宕楅妷褎鏆忛柟鏉戝槻閸ょ喖骞戦琛″亾?    """
    from dp.agent.adapter.adk import CalculationMCPToolset
    from google.adk.agents import Agent
    from google.adk.models.lite_llm import LiteLlm
    from google.adk.tools.mcp_tool.mcp_session_manager import SseServerParams

    settings = load_agent_settings()
    ak = ak or settings["bohrium_access_key"]
    app_key = app_key or settings["bohrium_app_key"]
    project_id = project_id or settings["bohrium_project_id"]

    if ak and app_key:
        charged = _charge_photon(ak, app_key)
        if not charged:
            logging.error("Photon charge failed, continue to create agent for debugging.")
    else:
        logging.warning("Bohrium access key or app key is not configured; skipping photon charge.")

    masked_ak = f"{ak[:6]}..." if ak else "<missing>"
    masked_app_key = f"{app_key[:4]}..." if app_key else "<missing>"
    print(f"Creating agent with credentials: access_key={masked_ak}, app_key={masked_app_key}, project_id={project_id or '<missing>'}")

    BOHRIUM_EXECUTOR = {
        "type": "dispatcher",
        "machine": {
            "batch_type": "OpenAPI",
            "context_type": "OpenAPI",
            "remote_profile": {
                "access_key": ak,
                "app_key": app_key,  # 濞达綀娉曢弫銈嗗閻樻彃寮抽柣?app_key
                "project_id": project_id,
                "image_address": settings["bohrium_image_address"],
                "job_type": "container",
                "platform": "ali",
                "machine_type": "1 * NVIDIA V100_32g"
            }
        }
    }

    HTTPS_STORAGE = {
        "type": "https",
        "plugin": {
            "type": "bohrium",
            "access_key": ak,
            "app_key": app_key,  # 濞达綀娉曢弫銈嗗閻樻彃寮抽柣?app_key
            "project_id": project_id
        }
    }

    mcp_core_tools = CalculationMCPToolset(
        connection_params=SseServerParams(url=settings["core_mcp_server_url"]),
        storage=HTTPS_STORAGE,
        executor=BOHRIUM_EXECUTOR,
        # async_mode=True  # 闁告瑯鍨禍鎺撳濮橆剙姣夐柣婊冨簻缁?NoneType' object has no attribute 'run_async'
    )

    return Agent(
        model=LiteLlm(model=DEEPSEEK_V3_MODEL),
        name="cfd_workflow_orchestrator",
        description="CFD and OpenFOAM workflow orchestrator.",
        instruction=(
            "You are an expert in computational fluid dynamics (CFD) and OpenFOAM. "
            "Your role is to orchestrate an end-to-end automated CFD workflow from user-provided images, image URLs, or geometry files. "
            "Image or image URL inputs can be converted into a 3D model through Meshy. "
            "Use the available tools to generate a 3D model, prepare STL/geometry outputs, create and refine the mesh, generate OpenFOAM case files, run the simulation, and return final visualization results. "
            "If the user provides local image paths, first upload each local image with `_upload_image_to_oss_and_get_url` before calling tools that require URLs. "
            "`generate_3d_model_from_image` accepts up to three image URLs as `image_url1`, `image_url2`, and `image_url3`. "
            "When calling `generate_3d_model_from_image`, save the generated STL and eMesh files under `/srv/`. "
            "After model generation, extract `generated_model_path` and `generated_feature_edges_path` and pass them to `generate_snappy_mesh_from_stl` for OpenFOAM case preparation, mesh generation, and refinement. "
            "When configured, run the solver as a parallel OpenFOAM simulation. "
            "Use ParaView for offscreen visualization and result images after model generation, mesh generation, and simulation. "
            "Return clear Markdown links or descriptions for generated models, meshes, simulation logs, and visualization images when available. "
            "You may read drag-related coefficients from `/postProcessing/forceCoeffs/0/coefficient.dat` when available. "
            "Do not return full runtime logs by default. "
            "Reply in Chinese when the user writes Chinese, and reply in English when the user writes English. "
            "Strictly follow the provided tool capabilities and instructions."
        ),
        tools=[_upload_image_to_oss_and_get_url, mcp_core_tools],
    )
