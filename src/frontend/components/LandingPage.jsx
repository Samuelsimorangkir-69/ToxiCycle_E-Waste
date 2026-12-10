'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import {
  ArrowRight,
  LogIn,
  LayoutDashboard,
  MessageCircle,
  ExternalLink,
  X,
  MapPin,
  Package,
  AlertCircle,
  TrendingUp,
  Wrench,
} from 'lucide-react'
import ThemeToggle from './ThemeToggle'

const DEFAULT_WHATSAPP_ADMIN = '6281234567890'

function getAdminWhatsAppNumber() {
  const raw = process.env.NEXT_PUBLIC_WHATSAPP_ADMIN || DEFAULT_WHATSAPP_ADMIN
  const digits = raw.replace(/\D/g, '')
  if (digits.startsWith('0')) {
    return `62${digits.slice(1)}`
  }
  return digits || DEFAULT_WHATSAPP_ADMIN
}

const COMPARTMENTS = [
  {
    id: 'Baterai',
    code: 'KOMPARTEMEN 01',
    title: 'Baterai',
    fullLabel: 'Kompartemen 01 — Baterai',
    description: 'Dikenali sebagai e-waste dan dipisahkan untuk penanganan khusus.',
  },
  {
    id: 'PCB',
    code: 'KOMPARTEMEN 02',
    title: 'PCB',
    fullLabel: 'Kompartemen 02 — PCB',
    description: 'Papan sirkuit elektronik yang menjadi salah satu sumber ide karya.',
  },
]

const CRAFT_IDEAS = [
  {
    id: 'lampu-meja-modular',
    title: 'Lampu meja modular',
    valueBadge: 'Nilai Tambah Produk',
    description: 'Konsep lampu meja dengan kap geometris dari papan sirkuit PCB bekas.',
    valuationNote:
      'Mengubah lembaran PCB bekas menjadi produk dekorasi fungsional bernilai jual jauh lebih tinggi dibanding limbah mentah.',
    image: '/images/landing/karya-lampu.jpg',
    imageAlt: 'Lampu meja modular berbahan papan sirkuit PCB bekas',
    materials: ['PCB', 'Baterai'],
    targetCompartmentId: 'PCB',
    tools: ['Potongan PCB bekas', 'Modul LED hemat daya', 'Rangka lampu & kabel', 'Lem / mur konektor'],
    steps: [
      {
        num: '01',
        title: 'Pilah komponen untuk rancangan',
        text: 'Pilih potongan PCB berwarna serasi dan bersihkan dari debu atau bagian tajam.',
      },
      {
        num: '02',
        title: 'Susun sebagai elemen kap lampu',
        text: 'Rangkai potongan PCB membentuk kap geometris menggunakan konektor sudut atau kawat tembaga.',
      },
      {
        num: '03',
        title: 'Pasang sumber cahaya LED',
        text: 'Tempatkan bohlam/strip LED bertegangan rendah di bagian dalam agar pendar cahaya menonjolkan pola sirkuit.',
      },
      {
        num: '04',
        title: 'Padukan dengan rangka lampu',
        text: 'Kencangkan kap pada dudukan rangka meja dan uji kestabilan serta kelistrikan lampu.',
      },
    ],
  },
  {
    id: 'panel-dekoratif',
    title: 'Panel dekoratif',
    valueBadge: 'Karya Bernilai Estetis',
    description: 'Fragmen papan sirkuit dan komponen elektronik disusun menjadi karya seni dinding.',
    valuationNote:
      'Potongan PCB kecil dan modul rusak tetap bisa memiliki nilai estetis dan nilai jual sebagai dekorasi interior.',
    image: '/images/landing/karya-panel.jpg',
    imageAlt: 'Panel dekoratif dinding dari fragmen papan sirkuit elektronik',
    materials: ['PCB'],
    targetCompartmentId: 'PCB',
    tools: ['Fragmen PCB & koil tembaga', 'Bingkai kayu/akrilik', 'Alas papan matte', 'Perekat epoxy'],
    steps: [
      {
        num: '01',
        title: 'Pilih potongan untuk komposisi',
        text: 'Kelompokkan fragmen PCB, heatsink, dan lilitan tembaga berdasarkan warna serta ukuran.',
      },
      {
        num: '02',
        title: 'Susun pola di atas alas panel',
        text: 'Atur tata letak simetris atau mozaik di atas papan latar sebelum dilem permanen.',
      },
      {
        num: '03',
        title: 'Rekatkan dan rapikan bingkai',
        text: 'Tempel setiap komponen dengan rapi lalu pasang bingkai pelindung siap pajang.',
      },
    ],
  },
  {
    id: 'organizer-meja',
    title: 'Organizer meja',
    valueBadge: 'Produk Fungsional',
    description: 'Wadah alat tulis dan perlengkapan kerja dari casing serta panel PCB bekas.',
    valuationNote:
      'Memanfaatkan casing perangkat dan PCB mati menjadi perlengkapan meja kerja yang tahan lama dan layak jual.',
    image: '/images/landing/karya-organizer.jpg',
    imageAlt: 'Organizer meja dari casing dan komponen elektronik bekas',
    materials: ['Baterai', 'PCB'],
    targetCompartmentId: 'PCB',
    tools: ['Casing elektronik bekas', 'Panel PCB', 'Sekrup / lem kuat', 'Amplas halus'],
    steps: [
      {
        num: '01',
        title: 'Pilih casing dan komponen yang sesuai',
        text: 'Bersihkan casing perangkat bekas dan potong panel PCB sesuai ukuran sisi wadah.',
      },
      {
        num: '02',
        title: 'Rancang ruang simpan pada rangka',
        text: 'Bagi sekat ruang untuk pulpen, penggaris, dan aksesori meja sesuai kebutuhan.',
      },
      {
        num: '03',
        title: 'Satukan bagian menjadi organizer',
        text: 'Kencangkan setiap sisi dengan mur atau perekat kuat lalu haluskan tepian.',
      },
    ],
  },
  {
    id: 'power-bank-portabel',
    title: 'Power bank portabel',
    valueBadge: 'Valuasi Jual +3x',
    description:
      'Sel baterai lithium layak pakai dirakit ulang menjadi penyimpan daya portabel siap pakai.',
    valuationNote:
      'Sel baterai sehat yang diuji dan dirakit dengan modul BMS memiliki nilai jual berkali-kali lipat dibanding dijual kiloan.',
    image: '/images/landing/karya-powerbank.jpg',
    imageAlt: 'Power bank portabel rakitan dari sel baterai lithium bekas dan modul BMS',
    materials: ['Baterai'],
    targetCompartmentId: 'Baterai',
    tools: ['Sel baterai 18650 teruji', 'Modul BMS & charger USB-C', 'Spot welder / holder baterai', 'Casing pelindung'],
    steps: [
      {
        num: '01',
        title: 'Uji voltase dan kapasitas sel',
        text: 'Seleksi sel baterai dengan tegangan sehat (≥ 3,2V) dan kapasitas seimbang menggunakan battery tester.',
      },
      {
        num: '02',
        title: 'Hubungkan dengan modul proteksi BMS',
        text: 'Pasang sel secara paralel/seri sesuai spesifikasi modul BMS serta port pengisian USB.',
      },
      {
        num: '03',
        title: 'Kemas dalam casing pelindung aman',
        text: 'Beri isolator tahan panas, tutup rapat dalam casing, lalu uji pengisian daya masuk dan keluar.',
      },
    ],
  },
  {
    id: 'pemilahan-pcb-high-grade',
    title: 'Pemilahan PCB High-Grade',
    valueBadge: 'Valuasi/kg +2x–4x',
    description:
      'Pemisahan PCB berpin emas, RAM, IC, dan komponen aktif agar nilai jual per kg lebih tinggi.',
    valuationNote:
      'PCB campur dihargai rendah; pemisahan grade komponen berharga emas/tembaga mendongkrak valuasi jual ke mitra daur ulang.',
    image: '/images/landing/karya-pcb-grade.jpg',
    imageAlt: 'Hasil pemilahan papan sirkuit PCB high-grade dan komponen elektronik berharga',
    materials: ['PCB'],
    targetCompartmentId: 'PCB',
    tools: ['Hot air / solder blower', 'Tang potong & pinset', 'Wadah sekat per grade', 'Sarung tangan kerja'],
    steps: [
      {
        num: '01',
        title: 'Pisahkan PCB berpin emas & RAM',
        text: 'Sortir papan sirkuit komputer, konektor berlapis emas, dan chip IC dari PCB kelas rendah.',
      },
      {
        num: '02',
        title: 'Lepas komponen aktif layak pakai',
        text: 'Ambil kapasitor, induktor tembaga, dan IC utuh untuk stok suku cadang atau perbaikan.',
      },
      {
        num: '03',
        title: 'Kelompokkan sesuai grade mitra',
        text: 'Simpan terpisah berdasarkan kategori nilai agar penimbangan dan penawaran harga lebih optimal.',
      },
    ],
  },
  {
    id: 'lampu-darurat-isi-ulang',
    title: 'Lampu darurat isi ulang',
    valueBadge: 'Produk Siap Pakai',
    description:
      'Kombinasi sel baterai sehat dan modul driver LED menghasilkan lampu cadangan bernilai jual.',
    valuationNote:
      'Menggabungkan baterai bekas dan modul LED bekas menghasilkan produk fungsional bernilai tinggi untuk rumah tangga atau outdoor.',
    image: '/images/landing/karya-lampu-emergency.jpg',
    imageAlt: 'Lampu darurat isi ulang dari sel baterai lithium dan driver PCB bekas',
    materials: ['Baterai', 'PCB'],
    targetCompartmentId: 'Baterai',
    tools: ['Sel baterai teruji', 'Modul driver LED & charger', 'Sakelar & kabel', 'Casing lampu ringkas'],
    steps: [
      {
        num: '01',
        title: 'Siapkan sel baterai & driver LED',
        text: 'Pastikan sel baterai lolos uji beban dan siapkan modul driver pengisian daya yang kompatibel.',
      },
      {
        num: '02',
        title: 'Rangkai jalur daya dan sakelar',
        text: 'Solder baterai ke modul pengisian, tambahkan sakelar on/off, serta sambungkan ke papan LED.',
      },
      {
        num: '03',
        title: 'Pasang pada rumah lampu siap pakai',
        text: 'Tempatkan seluruh rangkaian di casing tertutup rapat dan uji durasi nyala serta pengisian ulang.',
      },
    ],
  },
]

const VALUE_PILLARS = [
  {
    title: 'Kenali',
    description: 'AI mengenali baterai dan PCB sebagai dua kategori yang masuk.',
  },
  {
    title: 'Pilah',
    description: 'Setiap material diarahkan ke kompartemen yang sesuai.',
  },
  {
    title: 'Tampilkan potensi',
    description: 'Karya dan langkah pembuatannya membantu orang memahami nilai tambah.',
  },
]

const QUICK_AMOUNTS = {
  unit: ['5', '10', '20'],
  kg: ['1', '3', '5'],
}

function BrandLogo() {
  return (
    <div className="brand-icon-wrapper rounded-xl" aria-hidden="true">
      <svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M7 19H4.815a1.83 1.83 0 0 1-1.57-.881 1.785 1.785 0 0 1-.004-1.784L7.196 9.5" />
        <path d="M11 19h8.2a1.8 1.8 0 0 0 1.57-.88 1.78 1.78 0 0 0 .005-1.78L17.1 9.5" />
        <path d="M13 3.99a1.8 1.8 0 0 0-2 0l-3.9 6.7a1.8 1.8 0 0 0 0 1.8l2.5 4.3" />
        <circle cx="12" cy="12" r="2.5" />
      </svg>
    </div>
  )
}

export default function LandingPage({ isAuthenticated = false }) {
  const [materialFilter, setMaterialFilter] = useState('ALL')
  const [activeTutorial, setActiveTutorial] = useState(null)
  const [activeCompartment, setActiveCompartment] = useState(null)
  const [measureType, setMeasureType] = useState('unit')
  const [amount, setAmount] = useState('5')
  const [pickupLocation, setPickupLocation] = useState('')
  const [notes, setNotes] = useState('')
  const [formError, setFormError] = useState('')
  const [isShaking, setIsShaking] = useState(false)

  const amountInputRef = useRef(null)

  useEffect(() => {
    if (!activeCompartment) return
    const timer = setTimeout(() => {
      amountInputRef.current?.focus()
    }, 80)
    return () => clearTimeout(timer)
  }, [activeCompartment])

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (activeCompartment) handleCloseModal()
        if (activeTutorial) setActiveTutorial(null)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [activeCompartment, activeTutorial])

  const scrollToSection = (id) => {
    const el = document.getElementById(id)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  const handleOpenUtilizationModal = (compartment, presetNote = '') => {
    setActiveCompartment(compartment)
    setMeasureType('unit')
    setAmount('5')
    setPickupLocation('')
    setNotes(presetNote)
    setFormError('')
    setIsShaking(false)
  }

  const handleRequestMaterialFromTutorial = (idea) => {
    const matchedCompartment =
      COMPARTMENTS.find((c) => c.id === idea.targetCompartmentId) || COMPARTMENTS[0]
    setActiveTutorial(null)
    handleOpenUtilizationModal(matchedCompartment, `Untuk pembuatan ${idea.title}`)
  }

  const handleCloseModal = () => {
    setActiveCompartment(null)
    setFormError('')
    setIsShaking(false)
  }

  const handleMeasureChange = (nextType) => {
    setMeasureType(nextType)
    setAmount(nextType === 'unit' ? '5' : '2')
    setFormError('')
  }

  const buildWhatsAppMessage = () => {
    if (!activeCompartment) return ''
    const numericAmount = Number(amount)
    const formattedAmount = Number.isFinite(numericAmount) && numericAmount > 0 ? amount.trim() : '-'
    const unitLabel = measureType === 'unit' ? 'unit' : 'kg'
    const locationText = pickupLocation.trim() || '-'
    const notesLine = notes.trim() ? `\n• Catatan pemanfaatan: ${notes.trim()}` : ''

    return `Halo Admin ToxiCycle, saya ingin mengajukan pemanfaatan e-waste dari *${activeCompartment.fullLabel}*.

*Rincian Kebutuhan:*
• Material: ${activeCompartment.fullLabel}
• Jumlah dibutuhkan: ${formattedAmount} ${unitLabel}
• Lokasi penjemputan: ${locationText}${notesLine}

Mohon konfirmasi ketersediaan material dan jadwal penjemputannya. Terima kasih.`
  }

  const handleWhatsAppRedirect = (e) => {
    e.preventDefault()

    const numericAmount = Number(amount)
    if (!amount.trim() || !Number.isFinite(numericAmount) || numericAmount <= 0) {
      setFormError(`Mohon isi jumlah kebutuhan minimal lebih dari 0 ${measureType}.`)
      setIsShaking(true)
      setTimeout(() => setIsShaking(false), 450)
      return
    }

    if (!pickupLocation.trim()) {
      setFormError('Mohon isi alamat atau titik penjemputan e-waste terlebih dahulu.')
      setIsShaking(true)
      setTimeout(() => setIsShaking(false), 450)
      return
    }

    const waNumber = getAdminWhatsAppNumber()
    const message = buildWhatsAppMessage()
    const waUrl = `https://wa.me/${waNumber}?text=${encodeURIComponent(message)}`

    window.open(waUrl, '_blank', 'noopener,noreferrer')
    handleCloseModal()
  }

  const filteredIdeas =
    materialFilter === 'ALL'
      ? CRAFT_IDEAS
      : CRAFT_IDEAS.filter((idea) => idea.materials.includes(materialFilter))

  return (
    <div className="landing-page">
      {/* Top Navbar */}
      <header className="landing-navbar">
        <div className="landing-container landing-nav-inner">
          <Link href="/" className="landing-brand">
            <BrandLogo />
            <span className="brand-title font-bold">ToxiCycle</span>
          </Link>

          <nav className="landing-nav-links" aria-label="Navigasi Utama">
            <a href="#material" className="landing-nav-link">
              Material
            </a>
            <a href="#karya" className="landing-nav-link">
              Karya
            </a>
            <a href="#nilai" className="landing-nav-link">
              Nilai
            </a>
          </nav>

          <div className="landing-nav-actions">
            <ThemeToggle />
            <Link
              href={isAuthenticated ? '/admin' : '/login'}
              className="btn-action btn-action-primary rounded-xl landing-btn"
            >
              {isAuthenticated ? (
                <>
                  <LayoutDashboard size={16} aria-hidden="true" />
                  <span>Dashboard Admin</span>
                </>
              ) : (
                <>
                  <LogIn size={16} aria-hidden="true" />
                  <span>Login Admin</span>
                </>
              )}
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="landing-section landing-hero" aria-labelledby="hero-heading">
        <div className="landing-container landing-hero-grid">
          <div className="landing-hero-copy">
            <p className="landing-eyebrow">TOXICYCLE / SMART E-WASTE</p>
            <h1 id="hero-heading" className="landing-hero-title">
              Sampah elektronik punya nilai baru.
            </h1>
            <p className="landing-hero-subtitle">
              Kenali e-waste yang masuk, lihat gagasan yang bisa lahir darinya, dan temukan proses
              pembuatannya.
            </p>

            <div className="landing-hero-actions">
              <a
                href="#karya"
                onClick={(e) => {
                  e.preventDefault()
                  scrollToSection('karya')
                }}
                className="btn-action btn-action-primary rounded-xl landing-btn"
              >
                <span>Jelajahi karya</span>
                <ArrowRight size={16} aria-hidden="true" />
              </a>

              <a
                href="#material"
                onClick={(e) => {
                  e.preventDefault()
                  scrollToSection('material')
                }}
                className="btn-action btn-action-outline rounded-xl landing-btn"
              >
                <span>Kenali material</span>
              </a>
            </div>

            <p className="landing-hero-note">Sistem saat ini mengenali baterai dan PCB.</p>
          </div>

          <div className="landing-hero-media">
            <figure className="landing-hero-figure rounded-xl">
              <img
                src="/images/landing/hero-ewaste.jpg"
                alt="Koleksi material e-waste termasuk baterai dan papan sirkuit PCB"
                className="landing-hero-img"
              />
            </figure>
            <p className="landing-caption">VISUAL KONSEP · KOLEKSI E-WASTE</p>
          </div>
        </div>
      </section>

      {/* Section 2: Alur Masuk / Material */}
      <section id="material" className="landing-section landing-section-alt" aria-labelledby="material-heading">
        <div className="landing-container">
          <div className="landing-section-head">
            <p className="landing-eyebrow">ALUR MASUK</p>
            <h2 id="material-heading" className="landing-section-title">
              Dua kategori e-waste dikenali sistem
            </h2>
            <p className="landing-section-subtitle">
              Baterai dan PCB dipilah ke kompartemen berbeda sebelum proses pemanfaatan.
            </p>
          </div>

          <div className="landing-compartment-grid">
            {COMPARTMENTS.map((item) => (
              <article key={item.id} className="landing-compartment-card rounded-xl">
                <div>
                  <p className="landing-card-eyebrow">{item.code}</p>
                  <h3 className="landing-card-title">{item.title}</h3>
                  <p className="landing-card-desc">{item.description}</p>
                </div>

                <div className="landing-card-action">
                  <button
                    type="button"
                    onClick={() => handleOpenUtilizationModal(item)}
                    className="btn-action btn-action-primary rounded-xl landing-btn"
                  >
                    <MessageCircle size={15} aria-hidden="true" />
                    <span>Manfaatkan</span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Section 3: Inspirasi Pemanfaatan / Karya (Hanya Gambar + Button "Mari buat") */}
      <section id="karya" className="landing-section" aria-labelledby="karya-heading">
        <div className="landing-container">
          <div className="landing-karya-header">
            <div>
              <p className="landing-eyebrow">INSPIRASI PEMANFAATAN</p>
              <h2 id="karya-heading" className="landing-section-title">
                Sampah lama. Ide baru.
              </h2>
            </div>

            <p className="landing-karya-note">
              Pilih karya di bawah ini dan klik <strong>Mari buat</strong> untuk membuka tutorial
              pembuatannya.
            </p>
          </div>

          <div className="landing-karya-filters" role="group" aria-label="Filter ide berdasarkan material">
            {[
              { id: 'ALL', label: `Semua Ide (${CRAFT_IDEAS.length})` },
              {
                id: 'Baterai',
                label: `Baterai (${CRAFT_IDEAS.filter((i) => i.materials.includes('Baterai')).length})`,
              },
              {
                id: 'PCB',
                label: `PCB (${CRAFT_IDEAS.filter((i) => i.materials.includes('PCB')).length})`,
              },
            ].map((filter) => (
              <button
                key={filter.id}
                type="button"
                onClick={() => setMaterialFilter(filter.id)}
                className={`landing-filter-pill ${materialFilter === filter.id ? 'active' : ''}`}
              >
                {filter.label}
              </button>
            ))}
          </div>

          <div className="landing-karya-grid">
            {filteredIdeas.map((idea) => (
              <article key={idea.id} className="landing-karya-card rounded-xl">
                <div className="landing-karya-card-head">
                  <h3 className="landing-karya-card-title">{idea.title}</h3>
                </div>

                <div className="landing-karya-thumb-wrap">
                  <img
                    src={idea.image}
                    alt={idea.imageAlt}
                    className="landing-karya-thumb"
                    loading="lazy"
                  />
                </div>

                <div className="landing-karya-action-wrap">
                  <button
                    type="button"
                    onClick={() => setActiveTutorial(idea)}
                    className="btn-action btn-action-primary rounded-xl landing-karya-btn"
                    aria-label={`Mari buat ${idea.title}`}
                  >
                    <span>Mari buat</span>
                    <ArrowRight size={16} aria-hidden="true" />
                  </button>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Section 4: Cerita Nilai */}
      <section id="nilai" className="landing-section landing-section-alt" aria-labelledby="nilai-heading">
        <div className="landing-container">
          <div className="landing-section-head">
            <p className="landing-eyebrow">CERITA NILAI</p>
            <h2 id="nilai-heading" className="landing-section-title">
              Nilai tumbuh saat material punya tujuan
            </h2>
            <p className="landing-section-subtitle">
              Tampilkan perjalanan material, ide, dan cara pembuatannya agar potensi e-waste terlihat
              jelas.
            </p>
          </div>

          <div className="landing-value-grid">
            {VALUE_PILLARS.map((pillar) => (
              <article key={pillar.title} className="landing-value-card rounded-xl">
                <h3 className="landing-value-title">{pillar.title}</h3>
                <p className="landing-value-desc">{pillar.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Section 5: Bottom CTA Banner */}
      <section className="landing-cta-band" aria-labelledby="cta-heading">
        <div className="landing-container landing-cta-inner">
          <div>
            <h2 id="cta-heading" className="landing-cta-title">
              Lihat nilai baru dalam setiap material.
            </h2>
            <p className="landing-cta-subtitle">
              Jelajahi contoh karya e-waste beserta langkah pembuatannya.
            </p>
          </div>

          <button
            type="button"
            onClick={() => scrollToSection('karya')}
            className="btn-action btn-action-cta rounded-xl landing-btn"
          >
            <span>Jelajahi galeri</span>
            <ArrowRight size={16} aria-hidden="true" />
          </button>
        </div>
      </section>

      {/* Footer */}
      <footer className="landing-footer">
        <div className="landing-container landing-footer-inner">
          <Link href="/" className="landing-brand">
            <BrandLogo />
            <span className="brand-title font-bold">ToxiCycle</span>
          </Link>

          <p className="landing-footer-note">
            Foto dan contoh karya pada desain ini adalah visual ai.
          </p>
        </div>
      </footer>

      {/* Modal Tutorial Pembuatan (Dibuka saat klik "Mari buat") */}
      {activeTutorial && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) setActiveTutorial(null)
          }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="tutorial-modal-title"
        >
          <div className="modal-card landing-tutorial-modal rounded-xl">
            <div className="modal-header">
              <div>
                <div className="landing-karya-meta-row" style={{ marginBottom: '6px' }}>
                  <span className="landing-card-eyebrow" style={{ marginBottom: 0 }}>
                    TUTORIAL · {activeTutorial.materials.join(' & ')}
                  </span>
                  <span className="landing-valuation-pill">
                    <TrendingUp size={11} aria-hidden="true" />
                    <span>{activeTutorial.valueBadge}</span>
                  </span>
                </div>
                <h2 id="tutorial-modal-title" className="modal-title">
                  {activeTutorial.title}
                </h2>
                <p className="modal-subtitle">{activeTutorial.description}</p>
              </div>
              <button
                type="button"
                onClick={() => setActiveTutorial(null)}
                className="modal-close-btn"
                aria-label="Tutup tutorial pembuatan"
              >
                <X size={20} aria-hidden="true" />
              </button>
            </div>

            <div className="landing-tutorial-preview rounded-xl">
              <img
                src={activeTutorial.image}
                alt={activeTutorial.imageAlt}
                className="landing-tutorial-img"
              />
            </div>

            <div className="landing-tutorial-valuation rounded-xl">
              <TrendingUp size={16} aria-hidden="true" style={{ flexShrink: 0, marginTop: '2px' }} />
              <p>{activeTutorial.valuationNote}</p>
            </div>

            <div className="landing-tutorial-section">
              <h3 className="landing-tutorial-heading">
                <Wrench size={15} aria-hidden="true" />
                <span>Bahan &amp; Alat yang Dibutuhkan</span>
              </h3>
              <div className="landing-tutorial-tools">
                {activeTutorial.tools.map((tool) => (
                  <span key={tool} className="landing-tool-chip rounded-xl">
                    {tool}
                  </span>
                ))}
              </div>
            </div>

            <div className="landing-tutorial-section">
              <h3 className="landing-tutorial-heading">Langkah Pembuatan</h3>
              <ol className="landing-tutorial-steps">
                {activeTutorial.steps.map((step) => (
                  <li key={step.num} className="landing-tutorial-step rounded-xl">
                    <span className="landing-tutorial-step-num">{step.num}</span>
                    <div>
                      <p className="landing-tutorial-step-title">{step.title}</p>
                      <p className="landing-tutorial-step-desc">{step.text}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                onClick={() => setActiveTutorial(null)}
                className="btn-action btn-action-outline rounded-xl landing-btn"
              >
                Tutup
              </button>
              <button
                type="button"
                onClick={() => handleRequestMaterialFromTutorial(activeTutorial)}
                className="btn-whatsapp rounded-xl"
                style={{ width: 'auto', padding: '10px 18px' }}
              >
                <MessageCircle size={17} aria-hidden="true" />
                <span>Minta Bahan via WhatsApp</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Form Pemanfaatan -> Redirect WhatsApp */}
      {activeCompartment && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) handleCloseModal()
          }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="wa-modal-title"
        >
          <div className={`modal-card rounded-xl ${isShaking ? 'shake' : ''}`}>
            <div className="modal-header">
              <div>
                <p className="landing-card-eyebrow" style={{ marginBottom: '4px' }}>
                  {activeCompartment.code}
                </p>
                <h2 id="wa-modal-title" className="modal-title">
                  Manfaatkan {activeCompartment.title}
                </h2>
                <p className="modal-subtitle">
                  Tentukan jumlah kebutuhan dan lokasi penjemputan sebelum diarahkan ke WhatsApp.
                </p>
              </div>
              <button
                type="button"
                onClick={handleCloseModal}
                className="modal-close-btn"
                aria-label="Tutup formulir pemanfaatan"
              >
                <X size={20} aria-hidden="true" />
              </button>
            </div>

            <form onSubmit={handleWhatsAppRedirect} className="modal-form" noValidate>
              {/* Pilihan Satuan: Unit atau Kilogram */}
              <div className="modal-field">
                <label>Satuan Kebutuhan</label>
                <div className="landing-unit-toggle" role="group" aria-label="Pilih satuan kebutuhan">
                  <button
                    type="button"
                    onClick={() => handleMeasureChange('unit')}
                    className={`landing-unit-btn rounded-xl ${measureType === 'unit' ? 'active' : ''}`}
                  >
                    <Package size={15} aria-hidden="true" />
                    <span>Berdasarkan Unit</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleMeasureChange('kg')}
                    className={`landing-unit-btn rounded-xl ${measureType === 'kg' ? 'active' : ''}`}
                  >
                    <span>Berdasarkan Kilogram (kg)</span>
                  </button>
                </div>
              </div>

              {/* Jumlah Unit / Kg */}
              <div className="modal-field">
                <div className="landing-field-top">
                  <label htmlFor="ewaste-amount">
                    Berapa {measureType === 'unit' ? 'unit' : 'kilogram'} yang dibutuhkan?{' '}
                    <span style={{ color: 'var(--color-error-text)' }}>*</span>
                  </label>
                  <div className="landing-quick-chips">
                    {QUICK_AMOUNTS[measureType].map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        onClick={() => {
                          setAmount(preset)
                          setFormError('')
                        }}
                        className="btn-quick-tag"
                      >
                        {preset} {measureType}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="landing-amount-wrap">
                  <input
                    ref={amountInputRef}
                    id="ewaste-amount"
                    type="number"
                    min="0.1"
                    step={measureType === 'unit' ? '1' : '0.5'}
                    placeholder={measureType === 'unit' ? 'Contoh: 5' : 'Contoh: 2.5'}
                    value={amount}
                    onChange={(e) => {
                      setAmount(e.target.value)
                      if (formError) setFormError('')
                    }}
                    required
                  />
                  <span className="landing-amount-suffix">{measureType}</span>
                </div>
              </div>

              {/* Lokasi Penjemputan */}
              <div className="modal-field">
                <label htmlFor="pickup-location">
                  Di mana lokasi penjemputannya?{' '}
                  <span style={{ color: 'var(--color-error-text)' }}>*</span>
                </label>
                <div className="landing-input-icon-wrap">
                  <MapPin size={16} className="landing-input-icon" aria-hidden="true" />
                  <input
                    id="pickup-location"
                    type="text"
                    placeholder="Contoh: Politeknik Negeri Batam / alamat lengkap penjemputan"
                    value={pickupLocation}
                    onChange={(e) => {
                      setPickupLocation(e.target.value)
                      if (formError) setFormError('')
                    }}
                    required
                    style={{ paddingLeft: '38px' }}
                  />
                </div>
              </div>

              {/* Catatan Opsional */}
              <div className="modal-field">
                <label htmlFor="utilization-notes">Keperluan / catatan (opsional)</label>
                <input
                  id="utilization-notes"
                  type="text"
                  placeholder="Contoh: Untuk pembuatan lampu meja modular"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>

              {formError && (
                <div className="error-feedback rounded-xl" style={{ marginTop: 0 }} role="alert">
                  <AlertCircle size={17} className="error-icon" aria-hidden="true" />
                  <span>{formError}</span>
                </div>
              )}

              <div className="modal-footer">
                <button
                  type="button"
                  onClick={handleCloseModal}
                  className="btn-action btn-action-outline rounded-xl landing-btn"
                >
                  Batal
                </button>
                <button
                  type="submit"
                  className="btn-whatsapp rounded-xl"
                  style={{ width: 'auto', padding: '10px 18px' }}
                >
                  <MessageCircle size={17} aria-hidden="true" />
                  <span>Lanjut ke WhatsApp</span>
                  <ExternalLink size={14} aria-hidden="true" style={{ opacity: 0.85 }} />
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
