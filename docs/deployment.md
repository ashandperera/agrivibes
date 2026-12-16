# Deployment

The running system is one Ubuntu 24.04 EC2 instance in `ap-southeast-2` (Sydney), account `286000720757`. It runs this fork's `compose.yaml`. The public page is `http://16.178.2.122:7860`.

| Item | Value |
| --- | --- |
| Instance | `i-0e36e19548bd96f39` |
| Type | `t3.micro`, 40 GB encrypted gp3, IMDSv2 hop limit 2 |
| Elastic IP | `16.178.2.122` (`eipalloc-07423a33d9ca26b52`) |
| Security group | `sg-04df9e9b4ad39bd3d` |
| Subnet | `subnet-07af77e57a048283f` in the default VPC |
| Checkout | `/opt/agrivibe` on `main` |
| IAM role | `agrivibe-ec2` |

Leave this instance running until the viva. The Elastic IP stays free only while it is attached to a running instance. Stopping the instance, or attaching a new address, changes the URL that was submitted.

## Network

The security group allows TCP 7860 from `0.0.0.0/0` and TCP 22 from the operator's own IP (`/32`) only. It does not allow 8000 or 8001. Compose publishes only the frontend port. The backend and FieldSat are reachable on the Compose network and nowhere else.

There is no SSH key pair. Management is SSM Session Manager. The instance role has `AmazonSSMManagedInstanceCore`, `ssm:GetParameter` on `arn:aws:ssm:ap-southeast-2:286000720757:parameter/agrivibe/*`, and `kms:Decrypt` for those parameters.

## Secrets

Parameter Store holds the values. Names, not values:

- `/agrivibe/OPENAI_API_KEY`
- `/agrivibe/PINECONE_API_KEY`
- `/agrivibe/COPERNICUS_CLIENT_ID`
- `/agrivibe/COPERNICUS_CLIENT_SECRET`
- `/agrivibe/LANGFUSE_PUBLIC_KEY`
- `/agrivibe/LANGFUSE_SECRET_KEY`
- `/agrivibe/LANGFUSE_BASE_URL` = `https://cloud.langfuse.com`
- `/agrivibe/LANGFUSE_ENVIRONMENT` = `production`
- `/agrivibe/MODERATION` = `true`
- `/agrivibe/FRONTEND_PORT` = `7860`

The six keys are SecureString. They are written into `/opt/agrivibe/.env` on the instance. That file is not in git and is not baked into an image. `compose.yaml` sets `LANGFUSE_ENVIRONMENT` to `production` when the variable is missing, and `AGRIVIBE_TIMEOUT` to 180. The backend image starts uvicorn with one worker and without `--reload`. FieldSat uses the live Copernicus client, not the FieldSat demo.

`SSM_PREFIX` in `backend/deploy/ssm_env.py` is for Lambda. It is unset on this server. The host `.env` is what Compose reads.

## Rebuild on a new instance

1. Sign in with `aws login --region ap-southeast-2`. Do not create long-term access keys.
2. Put the parameters above in SSM in `ap-southeast-2`.
3. Launch Ubuntu 24.04 in a public subnet of the default VPC. Use a current Free Tier type (`t3.micro` on a new account), a gp3 root volume of at least 40 GB, and the security group and instance role described above. Set the metadata hop limit to 2.
4. Allocate an Elastic IP and associate it. Submit that address. Do not replace it afterwards.
5. Install Docker and the AWS CLI v2. Ubuntu 24.04 has no apt package named `awscli`. Use `docker.io`, `docker-compose-v2`, and the official AWS CLI zip.
6. Clone `https://github.com/ashandperera/agrivibes.git` to `/opt/agrivibe` on `main`.
7. Write `/opt/agrivibe/.env` from the parameters. Do not print the values and do not commit the file.
8. From `/opt/agrivibe` run `docker compose up -d --build`. The first build on a `t3.micro` is long. A 4 GB swap file is what got this instance through the image build.
9. Open `http://<elastic-ip>:7860` and confirm HTTP 200. In Langfuse, confirm new traces arrive with environment `production`.

## After the viva

Release the Elastic IP, terminate the instance, and delete the `/agrivibe/` parameters. The OpenAI spend sits on the mentor's key, not on this AWS account. The AWS bill for this shape is the instance, the disk, and the address. The address costs money once it is no longer attached to a running instance.
