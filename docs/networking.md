# Networking Deep Dive — Request Lifecycle & VPC Topology

---

## 1. End-to-End Request Path (`http://<EC2_PUBLIC_IP>:8501` → PostgreSQL)

1. **DNS Resolution:** If using a custom domain/ALB or EC2 DNS (`ec2-x-x-x-x.compute-1.amazonaws.com`), the client resolves the hostname via recursive DNS (`dig` / `nslookup`) to an IPv4 address.
2. **TCP 3-Way Handshake:** Client sends `SYN` to `<EC2_PUBLIC_IP>:8501` (or `:8000` for API) → Internet Gateway routes to Public Subnet (`10.0.1.0/24`) → Linux kernel on EC2 responds `SYN-ACK` → Client replies `ACK`.
3. **Stateful Security Group Check (`ec2-sg`):** AWS evaluates inbound rules on `ec2-sg` (TCP `8501` / `8000` allowed). Because Security Groups are **stateful**, outbound return packets are automatically permitted without writing separate outbound rules per client IP.
4. **TLS / HTTP Request:** Streamlit (`:8501`) receives the HTTP request and calls FastAPI (`http://api:8000` over the internal Docker bridge network) with an `X-Request-ID` header. (In enterprise production behind an ALB/reverse proxy, TLS terminates at port `443` before forwarding HTTP internally.)
5. **App → Private RDS Query (`TCP 5432`):** FastAPI's `api_reader` pool opens a TCP socket to `<RDS_ENDPOINT>:5432` (`10.0.10.x` or `10.0.11.x`). RDS's Security Group (`rds-sg`) checks **source Security Group ID == `ec2-sg`** (not CIDR `0.0.0.0/0`), allows the connection, and FastAPI executes `BEGIN TRANSACTION READ ONLY` + `SELECT` on `analytics.*` / `ml.*`.
6. **Response:** PostgreSQL returns rows → FastAPI wraps JSON response with `X-Request-ID` → Streamlit renders Plotly charts → TCP response returns through the IGW to the browser.

---

## 2. Subnets, Route Tables, IGW vs. NAT & CIDR Allocation

| Subnet / Network | CIDR | IP Count | Route Table Target | Purpose |
|---|---|---|---|---|
| **VPC (`bic-vpc`)** | `10.0.0.0/16` | 65,536 | `local` | Private address space for all resources |
| **Public Subnet (AZ-a)** | `10.0.1.0/24` | 256 (251 usable) | `0.0.0.0/0` → Internet Gateway | Hosts EC2 app instance |
| **Private Subnet 1 (AZ-a)** | `10.0.10.0/24` | 256 (251 usable) | `local` only | RDS Subnet Group AZ-a |
| **Private Subnet 2 (AZ-b)** | `10.0.11.0/24` | 256 (251 usable) | `local` only | RDS Subnet Group AZ-b (HA/RDS requirement) |

- **Why No NAT Gateway?** A NAT Gateway costs `~$32/month` fixed plus per-GB processing. Keeping EC2 in the public subnet with a tight Security Group (`22` restricted to your `/32` IP) gives EC2 outbound internet access for `apt`/`docker pull` via the IGW at `$0` extra cost while keeping RDS completely unreachable from the public internet.

---

## 3. Security Groups vs. Network ACLs

| Feature | Security Group (SG) | Network ACL (NACL) |
|---|---|---|
| **Scope** | Instance / ENI level (`ec2-sg`, `rds-sg`) | Subnet boundary (all ENIs in subnet) |
| **State** | **Stateful** (return traffic auto-allowed) | **Stateless** (must allow ephemeral ports `1024–65535`) |
| **Rule Types** | Allow rules only | Explicit Allow **and** Deny rules |
| **Chaining** | Can reference another SG ID (`rds-sg` ← `ec2-sg`) | CIDR blocks only |

---

## 4. Network & Socket Diagnostic Commands

| Command | What It Verifies |
|---|---|
| `dig +short <rds-or-ec2-hostname>` / `nslookup <host>` | Confirms DNS resolution (note: private RDS DNS resolves to a `10.0.x.x` VPC IP). |
| `curl -v http://<EC2_IP>:8000/health/ready` | Traces DNS, TCP connect, HTTP status (`200`), and `X-Request-ID` header. |
| `ss -tulpn` | Lists listening TCP/UDP ports (`5432`, `8000`, `8501`) and owning processes on Linux. |
| `traceroute <host>` (or `tracert` on Windows) | Shows hop-by-hop routing; confirms public EC2 responds while private RDS drops at perimeter. |
