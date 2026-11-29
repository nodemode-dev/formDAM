import zipfile
from dataclasses import dataclass, field

CHUNK = 1 << 20
MEMBER_CAP = 512 * 1024 * 1024
TOTAL_CAP = 2 * 1024 * 1024 * 1024
MAX_MEMBERS = 20000
MAX_DEPTH = 3


class ArchiveTooLarge(ValueError):
    pass


@dataclass
class Budget:
    total_cap: int = TOTAL_CAP
    member_cap: int = MEMBER_CAP
    max_members: int = MAX_MEMBERS
    used: int = 0
    members: int = 0
    seen: dict = field(default_factory=dict)

    def count(self) -> None:
        self.members += 1
        if self.members > self.max_members:
            raise ArchiveTooLarge("the archive holds too many files to check")


def read_member(archive: zipfile.ZipFile, info: zipfile.ZipInfo, budget: Budget) -> bytes:
    cap = min(budget.member_cap, budget.total_cap - budget.used)
    if info.file_size > cap:
        raise ArchiveTooLarge(f"{info.filename} is too large to read")
    parts = []
    size = 0
    with archive.open(info) as handle:
        while True:
            block = handle.read(CHUNK)
            if not block:
                break
            size += len(block)
            if size > cap:
                raise ArchiveTooLarge(f"{info.filename} expands past the size limit")
            parts.append(block)
    budget.used += size
    return b"".join(parts)


def members(archive: zipfile.ZipFile, budget: Budget) -> list:
    infos = archive.infolist()
    if len(infos) + budget.members > budget.max_members:
        raise ArchiveTooLarge("the archive holds too many files to check")
    return infos
