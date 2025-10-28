import React from "react";
import { FaUsers, FaUserCheck, FaComments, FaLightbulb, FaThumbsUp } from "react-icons/fa";

export type KpiItem = {
  title: string;
  value: string;
  icon?: React.ReactNode;
};

function KpiCard({ title, value, icon }: { title: string; value: string; icon?: React.ReactNode }) {
  return (
    <div className="relative rounded-xl bg-[#ECF8FB] border border-[#DDEFF4] shadow-sm p-4 overflow-hidden">
      <span className="absolute left-0 top-0 h-full w-2 bg-[#1B8EA6] rounded-l-xl" />
      <div className="text-sm font-medium text-gray-600">{title}</div>
      <div className="mt-2 flex items-center justify-between">
        <div className="text-[28px] leading-none font-bold text-[#0B2E33]">{value}</div>
        <div className="h-9 w-9 rounded-full grid place-items-center bg-white/70">{icon}</div>
      </div>
    </div>
  );
}

type Props = {
  items?: KpiItem[];
};



export default function KpiGrid({ items }: Props) {
  const list = items && items.length ? items : [];

  // compute responsive columns so layout adapts to actual count
  const count = list.length || 0;
  const sm = Math.min(2, Math.max(1, count));
  const lg = Math.min(3, Math.max(1, count));
  // const md = Math.min(1, Math.max(1, count));
  // for xl, keep 5 when 5+ items, otherwise match count (so 4 => 4 cols)
  const xl = count >= 5 ? 5 : Math.max(1, count);
  // console.log("count>>>", count);
  const gridClass = `grid gap-4 grid-cols-1 sm:grid-cols-${sm} lg:grid-cols-${lg} xl:grid-cols-${xl}`;

  return (
    <div className={gridClass}>
      {list.map((it) => (
        <KpiCard key={it.title} title={it.title} value={it.value} icon={it.icon} />
      ))}
    </div>
  );
}
