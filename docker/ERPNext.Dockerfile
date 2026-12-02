ARG ERPNEXT_IMAGE=frappe/erpnext:v16.61.0
FROM ${ERPNEXT_IMAGE}

WORKDIR /home/frappe/frappe-bench
COPY --chown=frappe:root access_flow apps/access_flow
RUN env/bin/python -c 'from pathlib import Path; import sysconfig; Path(sysconfig.get_path("purelib"), "access_flow.pth").write_text(str(Path("apps/access_flow").resolve()) + "\n")'
