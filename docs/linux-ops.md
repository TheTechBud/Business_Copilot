# Linux Operations Reference — Business Copilot

Operational Linux commands used across local Ubuntu/Docker testing and AWS EC2 deployment.

| Command | Purpose & One-Line Explanation |
|---|---|
| `systemctl status docker` | Checks whether the Docker daemon is active and running via systemd. |
| `systemctl enable --now docker` | Starts Docker immediately and configures it to auto-start on EC2 reboot. |
| `journalctl -u docker -n 100 --no-pager` | Inspects the last 100 systemd journal log lines for the Docker service. |
| `ss -tulpn` | Lists all listening TCP/UDP sockets and the processes bound to them (replaces legacy `netstat`). |
| `curl -i http://localhost:8000/health/ready` | Verifies API readiness and prints HTTP status headers (expect `200` when DB is reachable, `503` otherwise). |
| `ps aux \| grep uvicorn` | Displays running processes and confirms the non-root user and flags for the API server. |
| `top` / `htop` | Monitors live CPU, memory, and load averages on the host during ETL or API stress. |
| `df -h` | Checks disk space usage across mounted filesystems to catch full Docker overlay/log volumes early. |
| `chmod 600 ~/.ssh/bic-ec2.pem` | Restricts private SSH key permissions to owner-read-only (required by OpenSSH). |
| `chown -R 1000:1000 /app` | Aligns directory ownership with the non-root container `appuser` (`uid=1000`). |
| `ssh -i ~/.ssh/bic-ec2.pem ubuntu@<EC2_IP>` | Opens an encrypted interactive shell session to the Ubuntu EC2 instance. |
| `scp -i ~/.ssh/bic-ec2.pem .env ubuntu@<EC2_IP>:~/app/.env` | Securely copies configuration files (never committed to Git) to the remote host over SSH. |
