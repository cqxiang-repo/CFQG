from .schema import Node, Edge, Slot, Candidate, plain


class GraphStore:
    def __init__(self):
        self.nodes={};self.edges=[];self.slots=[];self.decompositions={};self.initial_roots=[]

    def add_node(self,**values):
        node=Node(id="N{}".format(len(self.nodes)+1),**values)
        if node.kind not in {"situation","state","entity"}:raise ValueError("Invalid node kind")
        self.nodes[node.id]=node;return node

    def add_edge(self,source,target,relation,edge_type,step):
        edge=Edge(source,target,relation,edge_type,step);self.edges.append(edge)
        if edge_type=="atomic":self.nodes[target].epistemic_status="hypothetical"
        if edge_type=="entity_reference":self.nodes[target].epistemic_status=self.nodes[source].epistemic_status
        return edge

    def add_slots(self,node,elements,step):
        for fe in elements:
            if fe.status in {"partial","unresolved"}:
                self.slots.append(Slot("S{}".format(len(self.slots)+1),node.id,fe.role,fe.meaning,fe.status,fe.value,step))

    def path(self,node_id):
        incoming={e.target_id:e for e in self.edges if e.edge_type in {"atomic","entity_reference"}}
        chain=[];seen=set();current=node_id
        while current in incoming:
            if current in seen:raise ValueError("Cycle in creation path")
            seen.add(current);edge=incoming[current];node=self.nodes[current]
            chain.append({"node_id":current,"text":node.text,"relation":edge.relation,"edge_type":edge.edge_type})
            current=edge.source_id
        return [{"node_id":current,"text":self.nodes[current].text,"relation":None}]+list(reversed(chain))

    def candidates(self,config):
        result=[]
        for slot in self.slots:
            node=self.nodes[slot.source_node_id];cid="C{}".format(len(result)+1)
            result.append(Candidate(cid,slot.role,slot.meaning,slot.value_hint,slot.id,node.id,
                slot.status+"_slot",self.path(node.id),node.epistemic_status,slot.created_at_step,[cid],[slot.id]))
        if config["include_filled_anchors"]:
            for nid,record in self.decompositions.items():
                node=self.nodes[nid]
                for raw in record["core_fes"]:
                    fe=plain(raw)
                    if fe["status"]=="filled":
                        cid="C{}".format(len(result)+1)
                        result.append(Candidate(cid,fe["role"],fe["meaning"],fe["value"],None,nid,"contrastable_anchor",
                            self.path(nid),node.epistemic_status,node.created_at_step,[cid],[]))
        return result

    def snapshot(self):
        return plain({"nodes":list(self.nodes.values()),"edges":self.edges,"slots":self.slots,
                      "decompositions":self.decompositions,"initial_roots":self.initial_roots})

    @classmethod
    def from_snapshot(cls,data):
        graph=cls();graph.nodes={n["id"]:Node(**n) for n in data["nodes"]}
        graph.edges=[Edge(**e) for e in data["edges"]];graph.slots=[Slot(**s) for s in data["slots"]]
        graph.decompositions=data["decompositions"];graph.initial_roots=data["initial_roots"]
        return graph


def path_text(path,graph=None):
    text=path[0]["text"]
    for part in path[1:]:text+=" --{}--> {}".format(part["relation"],part["text"])
    if graph:
        links=["{} {} {}".format(graph.nodes[e.source_id].text,e.relation,graph.nodes[e.target_id].text)
               for e in graph.edges if e.edge_type=="initial_structural"]
        if links:text+="; Claim links: "+"; ".join(links)
    return text
