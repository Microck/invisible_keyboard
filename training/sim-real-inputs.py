"""Cache licensed external measurements in a private Modal volume, outside the checkout."""

import modal

app = modal.App("ik-q-audit-inputs")
physical = modal.Volume.from_name("ik-sim-real-q-sprint2", create_if_missing=True)
image = modal.Image.debian_slim(python_version="3.11").pip_install("remotezip==0.12.6", "mat-io==1.0.2")


@app.function(image=image, cpu=1, memory=3072, timeout=600, max_containers=4,
              volumes={"/physical":physical})
def cache(source):
    import hashlib
    import re
    from pathlib import Path
    from remotezip import RemoteZip
    import requests

    root = Path("/physical") / source
    root.mkdir(exist_ok=True)
    http = requests.Session()

    def file(url, name, magic, md5=None):
        dest = root / name
        if not dest.exists():
            tmp = dest.with_suffix(".partial")
            with http.get(url, stream=True, timeout=(15,35)) as res, tmp.open("wb") as out:
                res.raise_for_status()
                for block in res.iter_content(2**19):
                    out.write(block)
            with tmp.open("rb") as f:
                if f.read(len(magic)) != magic:
                    raise ValueError(f"{name}: expected {magic!r}")
            tmp.replace(dest)
        if md5:
            with dest.open("rb") as f:
                if hashlib.file_digest(f, "md5").hexdigest() != md5:
                    raise ValueError(f"{name}: source MD5 mismatch")
        return dest

    if source == "tapid":
        res = http.get("https://drive.google.com/drive/folders/1njXzVS1SN068bZraQMkag-MXow7iOZ7c", timeout=30)
        res.raise_for_status()
        entries = re.findall(r'data-id="([\w-]+)"[^>]{0,600}?data-tooltip="(study_P\d+\.npz) ', res.text)
        if len(set(entries)) != 18:
            raise ValueError("unrecognized public TapID listing")
        for fid, name in entries:
            file("https://drive.usercontent.google.com/download?export=download&confirm=t&id="+fid, name, b"PK")
    elif source == "wisdm":
        file("https://archive.ics.uci.edu/static/public/507/wisdm+smartphone+and+smartwatch+activity+and+biometrics+dataset.zip",
             "archive.zip", b"PK")
    elif source == "skinsource":
        from matio import load_from_mat
        import numpy as np
        mat = file("https://zenodo.org/api/records/10547601/files/impulseResponses.mat/content",
                   "impulseResponses.mat", b"MATLAB", "9226dcefe3f80809a06376fbaa42ae91")
        table = load_from_mat(str(mat))["dataTable"]
        rows = {(int(r.Model),int(r.Location)): np.asarray(r.Data).squeeze() for _,r in table.iterrows()}
        five = np.array([[rows[person,site] for site in range(6,11)] for person in range(1,5)])
        if five.shape != (4,5,522,72,3):
            raise ValueError("unexpected SkinSource geometry")
        np.save(root/"pad-inputs.npy", five)
    elif source == "sens3":
        uuid = "e7f8f6dd-b61c-42fc-bea9-5ff103cbe396"
        for material, number, fid in (
            ("wood",37,"a7fc88f4-91a7-4477-b533-23c22d12874c"),
            ("metal",32,"ad345e08-7848-4e38-9440-25502231af15"),
        ):
            with RemoteZip(f"https://data.4tu.nl/file/{uuid}/{fid}", session=http,
                           support_suffix_range=False, timeout=(15,35)) as archive:
                for person in (1,2):
                    for quantity in ("accelerations","forces"):
                        member = f"Material{number}/Tapping_Hardness/Participant{person}/{quantity}.csv"
                        dest = root / material / member
                        if not dest.exists():
                            dest.parent.mkdir(parents=True,exist_ok=True)
                            dest.write_bytes(archive.read(member))
    elif source == "palm":
        url = "https://zenodo.org/api/records/18656686/files/data_collection_samples.zip/content"
        with RemoteZip(url, session=http, support_suffix_range=False, timeout=(15,35)) as archive:
            for i in range(1,72,10):
                for quantity in ("imu_data","voltage_touch"):
                    member = f"sample_{i:03d}/{quantity}.csv"
                    dest = root / member
                    if not dest.exists():
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        dest.write_bytes(archive.read("data_collection_samples/" + member))
    else:
        raise ValueError(f"unknown source: {source}")
    physical.commit()
    return source


@app.local_entrypoint()
def main(sources: str = "tapid,wisdm,skinsource,sens3,palm"):
    for source in cache.map(sources.split(",")):
        print("Ready:", source)
