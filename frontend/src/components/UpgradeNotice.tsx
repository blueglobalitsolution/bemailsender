export default function UpgradeNotice({ feature }: { feature: string }) {
  return (
    <div className="max-w-lg mx-auto mt-16 bg-[#1C2227] border border-[#2C353D] rounded-xl p-8 text-center">
      <h1 className="text-2xl font-bold mb-2">Not in this package</h1>
      <p className="text-sm text-[#8E9BA8]">
        {feature} is not included in the current plan. A Super Admin can change the package.
      </p>
    </div>
  );
}
