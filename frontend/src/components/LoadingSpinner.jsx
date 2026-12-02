import { Loader2 } from 'lucide-react'

export default function LoadingSpinner({ label = 'Loading...' }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-zinc-200 bg-white py-10 text-zinc-600 shadow-xs">
      <Loader2 className="h-6 w-6 animate-spin text-yellow-500" />
      <p className="text-xs font-semibold">{label}</p>
    </div>
  )
}
