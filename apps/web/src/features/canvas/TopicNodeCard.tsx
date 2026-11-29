import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";

export type TopicFlowNode = Node<
  { title: string; isSelected: boolean; isDropTarget: boolean },
  "topic"
>;

export function TopicNodeCard({ data }: NodeProps<TopicFlowNode>) {
  const ring = data.isDropTarget
    ? "border-emerald-500 ring-4 ring-emerald-500/30"
    : data.isSelected
      ? "border-indigo-500 ring-2 ring-indigo-500/30"
      : "border-stone-300 dark:border-stone-600";

  return (
    <div
      className={`flex h-[44px] w-[180px] items-center justify-center rounded-lg border bg-white px-3 text-sm font-medium text-stone-800 shadow-sm dark:bg-stone-800 dark:text-stone-100 ${ring}`}
      title={data.title}
    >
      <Handle type="target" position={Position.Top} className="!opacity-0" isConnectable={false} />
      <span className="truncate">{data.title}</span>
      <Handle
        type="source"
        position={Position.Bottom}
        className="!opacity-0"
        isConnectable={false}
      />
    </div>
  );
}
