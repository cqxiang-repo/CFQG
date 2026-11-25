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

    def add_slots(self,node,specs,step):
        for spec in specs:
            self.slots.append(Slot("S{}".format(len(self.slots)+1),node.id,spec.anchor_frame_id,
                spec.anchor_role,spec.origin,spec.target,spec.known_constraint,step))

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
        if config["include_filled_anchors"]:
            raise ValueError("Filled-anchor candidates are not supported by the current protocol")
        result=[]
        for slot in self.slots:
            node=self.nodes[slot.source_node_id];cid="C{}".format(len(result)+1)
            result.append(Candidate(cid,slot.id,node.id,slot.frame_id,slot.anchor_role,slot.target,
                slot.known_constraint,slot.origin,self.path(node.id),node.epistemic_status,
                slot.created_at_step,[cid],[slot.id]))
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
    return text
