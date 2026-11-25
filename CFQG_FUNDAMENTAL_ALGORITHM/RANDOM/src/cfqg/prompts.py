from pathlib import Path
from .config import STAGES
from .utils import digest


class PromptLibrary:
    def __init__(self,directory):
        directory=Path(directory)
        expected={stage+"_"+kind+".txt" for stage in STAGES for kind in ("system","user")}
        if {p.name for p in directory.glob("*.txt")}!=expected:
            raise ValueError("CFQG needs exactly the twelve versioned prompt files")
        self.templates={stage:{kind:(directory/(stage+"_"+kind+".txt")).read_text(encoding="utf-8-sig").strip()
                              for kind in ("system","user")} for stage in STAGES}
        self.versions={stage:digest(values) for stage,values in self.templates.items()}

    def render(self,stage,**values):
        templates=self.templates[stage]
        return templates["system"],templates["user"].format_map(values)
