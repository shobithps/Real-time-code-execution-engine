import docker
import os
import uuid
import shutil
import logging

logger = logging.getLogger(__name__)

client = docker.from_env()

WORK_DIR = os.getenv("CODE_RUNNER_WORK_DIR", "/tmp/code-runner")

EXECUTION_CONFIG = {
    "python": {
        "image": "code-runner-python:latest",
        "filename": "main.py",
        "run_cmd": "python3 /sandbox/main.py < /sandbox/input.txt",
    },
    "java": {
        "image": "code-runner-java:latest",
        "filename": "Main.java",
        "run_cmd": "cp /sandbox/Main.java /tmp/ && javac /tmp/Main.java && java -cp /tmp Main < /sandbox/input.txt",
    },
    "cpp": {
        "image": "code-runner-cpp:latest",
        "filename": "main.cpp",
        "run_cmd": "cp /sandbox/main.cpp /tmp/ && g++ /tmp/main.cpp -o /tmp/main && /tmp/main < /sandbox/input.txt",
    },
}

MAX_OUTPUT_SIZE = 50_000
MAX_ERROR_SIZE = 10_000
CONTAINER_TIMEOUT = 10
MEMORY_LIMIT = "128m"
CPU_LIMIT = 500_000_000  # 0.5 CPU
PID_LIMIT = 64


def run_code_in_container(language: str, code: str, input_data: str = "") -> dict:
    config = EXECUTION_CONFIG.get(language)
    if not config:
        return {"stdout": "", "stderr": f"Unsupported language: {language}", "returncode": 1}

    exec_id = str(uuid.uuid4())
    tmpdir = os.path.join(WORK_DIR, exec_id)
    container = None

    try:
        os.makedirs(tmpdir, mode=0o755, exist_ok=True)

        filepath = os.path.join(tmpdir, config["filename"])
        with open(filepath, "w") as f:
            f.write(code)

        input_path = os.path.join(tmpdir, "input.txt")
        with open(input_path, "w") as f:
            f.write(input_data or "")

        container = client.containers.run(
            image=config["image"],
            command=["sh", "-c", config["run_cmd"]],
            volumes={tmpdir: {"bind": "/sandbox", "mode": "ro"}},
            network_mode="none",
            mem_limit=MEMORY_LIMIT,
            nano_cpus=CPU_LIMIT,
            pids_limit=PID_LIMIT,
            read_only=True,
            tmpfs={"/tmp": "size=64m"},
            user="runner",
            detach=True,
        )

        try:
            result = container.wait(timeout=CONTAINER_TIMEOUT)
            exit_code = result.get("StatusCode", 1)
        except Exception:
            try:
                container.kill()
            except Exception:
                pass
            return {
                "stdout": "",
                "stderr": f"Execution timed out ({CONTAINER_TIMEOUT}s limit)",
                "returncode": 124,
            }

        stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
        stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")

        return {
            "stdout": stdout[:MAX_OUTPUT_SIZE],
            "stderr": stderr[:MAX_ERROR_SIZE],
            "returncode": exit_code,
        }

    except docker.errors.ImageNotFound:
        logger.error(f"Execution image not found for {language}")
        return {
            "stdout": "",
            "stderr": f"Execution image not found for {language}. Run: docker compose build code-runner-{language}",
            "returncode": 1,
        }
    except Exception as e:
        logger.error(f"Container execution error: {e}")
        return {"stdout": "", "stderr": f"Execution error: {str(e)}", "returncode": 1}
    finally:
        if container:
            try:
                container.remove(force=True)
            except Exception:
                pass
        shutil.rmtree(tmpdir, ignore_errors=True)
