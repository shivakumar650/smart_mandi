import { useRef, useState } from 'react'
import { Camera, LoaderCircle } from 'lucide-react'
import { Alert } from './parts.jsx'
import { useLang } from '../i18n.jsx'

function readPlate(text) {
  const compact = text.toUpperCase().replace(/[^A-Z0-9]/g, '')
  const match = compact.match(/[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{4}|\d{2}BH\d{4}[A-Z]{1,2}/)
  return match?.[0] || ''
}

export default function VehiclePlateScanner({ onDetected }) {
  const { t } = useLang()
  const input = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function scan(file) {
    setBusy(true)
    setError('')
    try {
      const { createWorker } = await import('tesseract.js')
      const worker = await createWorker('eng')
      try {
        const { data } = await worker.recognize(file)
        const plate = readPlate(data.text)
        if (!plate) {
          setError(t('veh.scanUnreadable'))
          return
        }
        onDetected(plate)
      } finally {
        await worker.terminate()
      }
    } catch (scanError) {
      setError(t('veh.scanFailed', { message: scanError.message || t('veh.scanTryAgain') }))
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ''
    }
  }

  return <>
    <input ref={input} className="visually-hidden" type="file" accept="image/*" capture="environment" aria-label={t('veh.scan')} onChange={(event) => event.target.files?.[0] && scan(event.target.files[0])} />
    <button type="button" className="btn ghost plate-scan" onClick={() => input.current?.click()} disabled={busy}>
      {busy ? <LoaderCircle className="spin" size={16} /> : <Camera size={16} />}
      {busy ? t('veh.scanning') : t('veh.scan')}
    </button>
    <Alert>{error}</Alert>
  </>
}
