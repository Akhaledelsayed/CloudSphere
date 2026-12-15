"""CloudSphere course project. See README.md for setup and attribution."""

import json
import re
import subprocess
import uuid
from pathlib import Path

import streamlit as st


OPERATIONS = [
    "Create VM interactively",
    "Create VM from configuration file",
    "Create Dockerfile",
    "Build Docker image",
    "List local Docker images",
    "List running containers",
    "Stop container",
    "Search local images",
    "Search Docker Hub",
    "Pull Docker image",
]


def run_command(args, timeout=30):
    """Keep arguments separate so user input is never passed to a shell."""
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"{args[0]} was not found. Check its installation and PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"{args[0]} timed out after {timeout} seconds. Check its state before retrying."
        ) from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"{args[0]} failed: {detail or 'No diagnostic output.'}")
    return (result.stdout + result.stderr).strip()


def docker_argument(value, label):
    value = value.strip()
    if not value or value.startswith("-") or any(c.isspace() for c in value):
        raise ValueError(f"Enter a {label} without spaces or a leading dash.")
    return value


def create_dockerfile(directory, content):
    if not directory.strip() or not content.strip():
        raise ValueError("Enter an existing save directory and Dockerfile contents.")
    folder = Path(directory).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError("The save directory does not exist.")
    target = folder / "Dockerfile"
    try:
        # Do not overwrite a Dockerfile that may belong to another project.
        with target.open("x", encoding="utf-8") as output:
            output.write(content.rstrip() + "\n")
    except FileExistsError as exc:
        raise ValueError("A Dockerfile already exists. Choose another directory.") from exc
    return f"Saved {target}"


def build_image(dockerfile, image):
    image = docker_argument(image, "Docker image name/tag")
    if not dockerfile.strip():
        raise ValueError("Enter the Dockerfile path.")
    path = Path(dockerfile).expanduser().resolve()
    if not path.is_file():
        raise ValueError("The Dockerfile does not exist.")
    return run_command(
        ["docker", "build", "-t", image, "-f", str(path), str(path.parent)],
        timeout=900,
    )


def list_images():
    return run_command(["docker", "image", "ls"])


def list_running_containers():
    return run_command(["docker", "ps"])


def stop_container(container):
    container = docker_argument(container, "container ID or name")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", container):
        raise ValueError("Invalid container ID or name.")
    return run_command(["docker", "stop", container], timeout=120)


def search_local_images(query):
    query = query.strip().casefold()
    if not query:
        raise ValueError("Enter an image name or tag to search for.")
    output = run_command(["docker", "image", "ls", "--format", "{{json .}}"])
    matches = []
    for line in output.splitlines():
        if line.strip():
            row = json.loads(line)
            reference = f"{row.get('Repository', '')}:{row.get('Tag', '')}"
            if query in reference.casefold():
                matches.append(row)
    return matches


def search_dockerhub(query):
    return run_command(
        ["docker", "search", docker_argument(query, "Docker Hub search term")],
        timeout=60,
    )


def pull_image(image):
    return run_command(
        ["docker", "pull", docker_argument(image, "Docker image name/tag")],
        timeout=900,
    )


def parse_config(content):
    settings = {}
    required = {"name", "cpu", "memory", "disk_size", "iso"}
    for number, raw in enumerate(content.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not separator or key not in required or key in settings or not value:
            raise ValueError(f"Invalid or duplicate configuration entry on line {number}.")
        settings[key] = value
    missing = required - settings.keys()
    if missing:
        raise ValueError("Missing configuration fields: " + ", ".join(sorted(missing)))
    return settings


def create_vm(cpu, memory, disk_size, iso, name, storage):
    try:
        cpu, memory = int(str(cpu)), int(str(memory))
    except (TypeError, ValueError) as exc:
        raise ValueError("CPU and memory must be whole numbers.") from exc
    if not 1 <= cpu <= 64 or not 256 <= memory <= 262144:
        raise ValueError("Use 1-64 CPU cores and 256-262144 MB of memory.")
    disk_size = str(disk_size).strip().upper()
    if not re.fullmatch(r"[1-9][0-9]{0,3}G", disk_size):
        raise ValueError("Disk size must be a whole number of GB, for example 2G.")
    name = name.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", name):
        raise ValueError("VM name: use 1-40 letters, digits, underscores or hyphens.")
    if not iso.strip() or not storage.strip():
        raise ValueError("Enter the ISO path and VM save directory.")
    iso_path = Path(iso).expanduser().resolve()
    root = Path(storage).expanduser().resolve()
    if not iso_path.is_file() or iso_path.suffix.lower() != ".iso":
        raise ValueError("Choose an existing bootable .iso file.")
    if "," in str(iso_path) or "," in str(root):
        raise ValueError("ISO and VM save paths must not contain commas.")
    if root.exists() and not root.is_dir():
        raise ValueError("The VM save path must be a directory.")

    # Check both tools before allocating a new disk.
    run_command(["qemu-img", "--version"])
    run_command(["qemu-system-x86_64", "--version"])
    folder = root / f"{name}-{uuid.uuid4().hex[:10]}"
    folder.mkdir(parents=True, exist_ok=False)
    disk = folder / "disk.qcow2"
    log = folder / "qemu.log"
    run_command(["qemu-img", "create", "-f", "qcow2", str(disk), disk_size], timeout=120)
    args = [
        "qemu-system-x86_64", "-name", name, "-m", str(memory), "-smp", str(cpu),
        "-drive", f"file={disk},format=qcow2", "-cdrom", str(iso_path),
        "-boot", "order=d", "-nic", "user",
    ]
    with log.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(
            args, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
        )
    try:
        code = process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        return {"name": name, "pid": process.pid, "disk": str(disk), "log": str(log)}
    raise RuntimeError(f"QEMU exited during startup (code {code}). Inspect {log}. Disk retained.")


def show_result(operation, *args, **kwargs):
    try:
        with st.spinner("Running..."):
            result = operation(*args, **kwargs)
        if isinstance(result, list):
            if result:
                st.dataframe(result)
            else:
                st.info("No matching local images.")
        elif isinstance(result, dict):
            st.success("QEMU started. Verify the guest boots in its window.")
            st.json(result)
        else:
            st.success("Operation completed.")
            st.code(result or "Completed without output.")
    except (ValueError, OSError, RuntimeError, UnicodeError) as exc:
        st.error(str(exc))


UI_INFO = {
    "Create VM interactively": ("01", "VIRTUAL MACHINES", "Configure CPU, memory and storage, then boot a virtual machine from an ISO.", "QEMU"),
    "Create VM from configuration file": ("02", "VIRTUAL MACHINES", "Upload a reusable configuration file to provision a virtual machine.", "QEMU"),
    "Create Dockerfile": ("03", "DOCKER IMAGES", "Save build instructions in a new Dockerfile without replacing existing files.", "DOCKER"),
    "Build Docker image": ("04", "DOCKER IMAGES", "Build a local image from an existing Dockerfile and assign a name and tag.", "DOCKER"),
    "List local Docker images": ("05", "DOCKER IMAGES", "Inspect the images available on your local Docker engine.", "DOCKER"),
    "List running containers": ("06", "CONTAINERS", "Inspect active containers, their status and published ports.", "DOCKER"),
    "Stop container": ("07", "CONTAINERS", "Stop a selected running container after confirming its identity.", "DOCKER"),
    "Search local images": ("08", "DOCKER IMAGES", "Find an image by its repository name or tag in local storage.", "DOCKER"),
    "Search Docker Hub": ("09", "REGISTRY", "Discover images published on Docker Hub.", "DOCKER HUB"),
    "Pull Docker image": ("10", "REGISTRY", "Download an image from Docker Hub to your local Docker engine.", "DOCKER HUB"),
}

UI_CSS = """
<style>
[data-testid="stAppViewContainer"] {background: #f4f7fb;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stMainBlockContainer"] {max-width: 1080px; padding-top: 2rem; padding-bottom: 3rem;}
[data-testid="stSidebar"] {border-right: 1px solid #dce5ef;}
[data-testid="stSidebar"] [data-testid="stRadio"] label {padding: .32rem .2rem; font-size: .91rem;}
[data-testid="stForm"] {background: #fff; border: 1px solid #dbe5ef; border-radius: 16px; padding: 1.3rem; box-shadow: 0 5px 20px #20385008;}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stTextArea"] textarea {font-size: .95rem;}
.stButton button, .stFormSubmitButton button {border-radius: 9px; font-weight: 600; min-height: 42px;}
.cs-brand {display: flex; gap: 12px; align-items: center; margin: 8px 0 20px;}
.cs-mark {width: 40px; height: 40px; border-radius: 12px; background: #1464df; color: white; display: grid; place-items: center; font-weight: 800; font-size: 16px; flex-shrink:0;}
.cs-brand strong {font-size: 1.22rem; color: #142b46; letter-spacing: -.03em;}
.cs-muted {font-size: .78rem; color: #536780;}
.cs-eyebrow {color: #205bc4; font-size: .72rem; font-weight: 750; letter-spacing: .12em; margin-bottom: .65rem;}
.cs-hero {background: linear-gradient(115deg,#112b4d,#184b83); border-radius: 18px; padding: 24px 28px; color: #fff; margin-bottom: 10px;}
.cs-hero h1 {color: #fff; font-size: clamp(1.5rem,3vw,2.1rem); line-height:1.25; padding:0; margin: .3rem 0 .6rem; letter-spacing:-.03em;}
.cs-hero p {color:#d6e5fa; font-size:.95rem; margin:0; line-height:1.55;}
.cs-chip {display:inline-block; color:#dcecff; border:1px solid #ffffff45; border-radius:100px; font-size:.72rem; padding:5px 10px; letter-spacing:.07em; font-weight:650;}
.cs-section {margin: .65rem 0 .1rem; color:#243e5c; font-size:.77rem; font-weight:750; letter-spacing:.09em; text-transform:uppercase;}
.cs-sidefoot {border-top:1px solid #dce5ef; padding-top:14px; margin-top:16px; color:#536780; font-size:.8rem; line-height:1.6;}
@media(max-width:640px){.cs-hero{padding:18px;}.cs-hero h1{font-size:1.5rem;}[data-testid="stForm"]{padding:.8rem;}}
</style>
"""


def main():
    st.set_page_config(page_title="CloudSphere | Management Console", layout="wide", initial_sidebar_state="expanded")
    st.markdown(UI_CSS, unsafe_allow_html=True)
    st.sidebar.markdown("""<div class="cs-brand"><div class="cs-mark">CS</div><div><strong>CloudSphere</strong><div class="cs-muted">Management console</div></div></div><div class="cs-eyebrow">WORKSPACE / OPERATIONS</div>""", unsafe_allow_html=True)
    operation = st.sidebar.radio("Choose an action", OPERATIONS, label_visibility="collapsed")
    st.sidebar.markdown("""<div class="cs-sidefoot"><strong>Local workspace</strong><br>QEMU · Docker Engine<br>Cloud Computing and Networking<br><br>Use on a trusted computer only.</div>""", unsafe_allow_html=True)
    number, category, description, engine = UI_INFO[operation]
    st.markdown(f"""<div class="cs-hero"><span class="cs-chip">{engine} &nbsp; / &nbsp; {number} OF 10</span><h1>{operation}</h1><p>{description}</p></div>""", unsafe_allow_html=True)
    st.markdown(f'<div class="cs-section">{category} / Operation workspace</div>', unsafe_allow_html=True)

    if operation in OPERATIONS[:2]:
        st.info("QEMU opens a separate window on this computer. Supply a bootable x86-64 ISO.")
        with st.form("vm"):
            if operation == OPERATIONS[0]:
                name = st.text_input("VM name", "course-vm")
                c1, c2, c3 = st.columns(3)
                cpu = c1.number_input("CPU cores", 1, 64, 1)
                memory = c2.number_input("Memory (MB)", 256, 262144, 512, step=256)
                disk_size = c3.text_input("Disk size", "2G", help="Whole number in GB, e.g. 2G.")
                iso = st.text_input("ISO path", placeholder=r"D:\QEMU\CorePure64-17.1.iso")
            else:
                st.caption("Required fields: name, cpu, memory, disk_size, iso. See README for an example.")
                uploaded = st.file_uploader("Configuration file", type=["txt", "conf"])
            storage = st.text_input("VM save directory", str(Path.home() / "CloudSphere-VMs"))
            submitted = st.form_submit_button("Create and launch VM", type="primary")
        if submitted:
            if operation == OPERATIONS[0]:
                show_result(create_vm, cpu, memory, disk_size, iso, name, storage)
            elif uploaded is None:
                st.error("Upload a configuration file first.")
            else:
                try:
                    settings = parse_config(uploaded.getvalue().decode("utf-8-sig"))
                    show_result(create_vm, **settings, storage=storage)
                except (ValueError, UnicodeError) as exc:
                    st.error(str(exc))
        st.caption("Shut down from inside the guest. Disks remain in the save directory after shutdown.")

    elif operation == "Create Dockerfile":
        with st.form("dockerfile"):
            directory = st.text_input("Existing save directory", placeholder=r"C:\Users\you\Docker-Test")
            content = st.text_area("Dockerfile contents", 'FROM alpine:3.22\nCMD ["echo", "CloudSphere"]', height=180)
            submitted = st.form_submit_button("Create Dockerfile", type="primary")
        if submitted:
            show_result(create_dockerfile, directory, content)

    elif operation == "Build Docker image":
        with st.form("build"):
            dockerfile = st.text_input("Dockerfile path", placeholder=r"C:\Users\you\Docker-Test\Dockerfile")
            image = st.text_input("Image name:tag", "cloudsphere-demo:1")
            submitted = st.form_submit_button("Build image", type="primary")
        if submitted:
            show_result(build_image, dockerfile, image)

    elif operation == "List local Docker images":
        if st.button("List images", type="primary"):
            show_result(list_images)

    elif operation == "List running containers":
        if st.button("List running containers", type="primary"):
            show_result(list_running_containers)

    elif operation == "Stop container":
        with st.form("stop"):
            container = st.text_input("Container ID or name", placeholder="Enter the exact container ID or name")
            confirmed = st.checkbox("I confirm this is the container I want to stop")
            submitted = st.form_submit_button("Stop container", type="primary")
        if submitted:
            if confirmed:
                show_result(stop_container, container)
            else:
                st.error("Confirm the selected container before stopping it.")

    elif operation == "Search local images":
        with st.form("local_search"):
            query = st.text_input("Image name or tag", placeholder="e.g. nginx:alpine")
            submitted = st.form_submit_button("Search local images", type="primary")
        if submitted:
            show_result(search_local_images, query)

    elif operation == "Search Docker Hub":
        with st.form("hub_search"):
            query = st.text_input("Image name", "alpine")
            submitted = st.form_submit_button("Search Docker Hub", type="primary")
        if submitted:
            show_result(search_dockerhub, query)

    elif operation == "Pull Docker image":
        with st.form("pull"):
            image = st.text_input("Image name:tag", "alpine:3.22")
            submitted = st.form_submit_button("Pull image", type="primary")
        if submitted:
            show_result(pull_image, image)


if __name__ == "__main__":
    main()
