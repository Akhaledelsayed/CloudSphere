# CloudSphere

A local course project for Cloud Computing and Networking. Python and Streamlit provide a simple interface to QEMU and Docker. The scope follows the two-page `Project Description_Fall25.pdf` supplied for the course.

## Required actions

1. Create a QEMU VM interactively.
2. Create a QEMU VM from a configuration file.
3. Create a Dockerfile using a save directory and entered contents.
4. Build a Docker image from a Dockerfile and image name/tag.
5. List local Docker images.
6. List running containers.
7. Stop a selected container.
8. Search local images by name/tag.
9. Search Docker Hub.
10. Pull an image from Docker Hub.

All application logic and UI are in `app.py`. There are no monitoring, research, resource-advisor, or extra management screens.

## Setup on Windows

Use Python 3.12, Docker Desktop in Linux-container mode, QEMU for Windows, and a bootable x86-64 ISO. Docker Engine must be running. Make `docker`, `qemu-img`, and `qemu-system-x86_64` available on PATH. The application reports missing tools and command failures.

Create an environment **outside this repository**, then install the one direct dependency:

```powershell
python -m venv "$env:LOCALAPPDATA\CloudSphere-env"
$python = "$env:LOCALAPPDATA\CloudSphere-env\Scripts\python.exe"
& $python -m pip install -r requirements.txt
# If QEMU is installed at D:\QEMU, add it for this terminal session:
$env:Path = 'D:\QEMU;' + $env:Path
& $python -B -m streamlit run app.py --server.address 127.0.0.1
```

Open the local address printed by Streamlit, normally <http://127.0.0.1:8501>. Select one of the ten actions in the sidebar. Details are in `User_Manual.pdf`.

## VM configuration example

Save this as a UTF-8 `.txt` or `.conf` file outside the repository. Replace the ISO path with an actual bootable file on this computer:

```text
# A small disposable VM
name=course-vm
cpu=1
memory=512
disk_size=2G
iso=C:\path\to\bootable.iso
```

Upload it under **Create VM from configuration file** and choose a VM save directory. All five fields are required; duplicate or unknown fields are rejected. Blank lines and lines beginning with `#` are allowed. Disk size is a whole number of GB followed by `G`. CPU must be 1-64 cores and RAM 256-262144 MB; choose values your host can support. These ranges are input limits, not capacity guarantees.

Both VM actions create a new unique subdirectory containing `disk.qcow2` and `qemu.log`. The default storage is `CloudSphere-VMs` in your home directory, outside this repository. QEMU opens a native window on the host. A successful startup check only means the process survived its first second; verify the guest boots. Shut down from inside the guest. Live ISO boot does not install an OS on the disk. This project has no VM restart or deletion screen. Paths containing commas are rejected because QEMU uses comma-separated drive options.

## Docker usage

Dockerfile creation requires an existing directory and refuses to replace an existing Dockerfile. For a small example:

```dockerfile
FROM alpine:3.22
CMD ["echo", "CloudSphere"]
```

The build context is the Dockerfile's directory. Enter a name such as `cloudsphere-demo:1`. Local search matches repository/name/tag text without regard to case. List running containers uses `docker ps`, so stopped containers are intentionally absent. Stopping a container requires its name/ID and confirmation. A container must already exist; creating containers is outside the required application scope. Hub search and pulling need network access. Builds and pulls run synchronously, with a 15-minute timeout; inspect Docker state before retrying a timeout.

## Submission and testing

The repository contains exactly seven deliverable files: `app.py`, `requirements.txt`, `README.md`, `LICENSE`, `.gitignore`, `User_Manual.pdf`, and `Project_and_Testing_Report.pdf`. The report records the actual integration environment, outcomes, timings, screenshots, invalid-input tests, and limitations. External test scripts, logs, browser tools, and PDF-generation dependencies are kept outside the repository.

Use this application locally as a trusted user. It controls host Docker/QEMU tools and has no authentication. Keep it bound to localhost. Use trusted Dockerfiles/images, select only your own containers, and keep valuable VM data separate. Source, documentation, and results should be reviewed and understood before academic submission.

## License and attribution

This simplified course version is maintained under the GitHub account **Akhaledelsayed**. It adapts the earlier CloudSphere implementation in [nourdawoud/cloud-management-system](https://github.com/nourdawoud/cloud-management-system), reviewed at commit `3b0b7c6472c0fd7f19409cb1ab99b6b3b97f4ca5`.

The original MIT license and `Copyright (c) 2026 nourdawoud` notice are preserved unchanged in `LICENSE`. Ownership of this new repository does not replace the earlier authors' copyright or contributions.

The earlier implementation identifies [MennaSherieff/Cloud-Management-and-Virtualization-System](https://github.com/MennaSherieff/Cloud-Management-and-Virtualization-System) as the public reference for requirements and behavior, reviewed at revision `ae8079e1c98dae71e026cc4337a76792cb7ffd76`. That attribution is retained. The reference project's source tree and manual are not redistributed here.

OpenAI Codex assisted with consolidation, documentation, and testing. The maintainer is responsible for understanding the submitted work and following the instructor's rules on external code, team contributions, and AI assistance. Docker, QEMU, Streamlit, and guest operating systems retain their own licenses; their binaries and ISO images are not bundled.
