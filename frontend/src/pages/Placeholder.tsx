export default function Placeholder({ title, milestone, scope }: { title: string; milestone?: number; scope: string }) {
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-2">{title}</h1>
      <div className="bg-white border border-slate-200 rounded p-5 max-w-xl">
        <p className="text-sm">Not implemented yet.{milestone ? ` Planned for Milestone ${milestone}.` : " Not part of Milestones 1 to 4."}</p>
        <p className="text-sm text-slate-500 mt-2">{scope}</p>
      </div>
    </div>
  );
}
