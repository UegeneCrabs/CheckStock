import { Icon, RocketGlyph } from './Icon'
import './WarehouseError.css'

function RetryButton({ onRetry }: { onRetry?: () => void }) {
  return (
    <button className="retry" type="button" disabled={!onRetry} aria-busy={!onRetry} onClick={onRetry}>
      <Icon name="retry" size={20} className="retry-icon" />
      Повторить
    </button>
  )
}

export function StartupError({ onRetry }: { onRetry: () => void }) {
  return (
    <main className="startup-error">
      <div className="startup-bar">
        <div className="startup-brand">
          <svg viewBox="0 0 32 32" aria-hidden="true">
            <defs>
              <linearGradient id="startup-brand" x2=".8" y2="1">
                <stop stopColor="#6c7cff" />
                <stop offset="1" stopColor="#315efb" />
              </linearGradient>
            </defs>
            <rect width="32" height="32" rx="9" fill="url(#startup-brand)" />
            <g transform="rotate(45 16 16) scale(.86) translate(2.6 2.6)">
              <RocketGlyph />
            </g>
          </svg>
          РАКЕТА
        </div>
        <AnimationPause />
      </div>
      <div className="startup-message">
        <WarehouseScene />
        <div role="alert"><h1>Сайт не отвечает</h1></div>
        <p>Не удалось проверить сессию. Попробуйте ещё раз.</p>
        <RetryButton onRetry={onRetry} />
      </div>
    </main>
  )
}

function AnimationPause() {
  return (
    <label className="switch">
      <input type="checkbox" aria-label="Приостановить анимацию" />
      <Icon name="pause" className="pause" size={18} />
      <Icon name="play" className="play" size={18} />
    </label>
  )
}

export function WarehouseError({ title, detail, onRetry }: { title: string; detail: string; onRetry?: () => void }) {
  return (
    <div className="startup-error warehouse-error">
      <AnimationPause />
      <div className="startup-message">
        <WarehouseScene />
        <div role="alert">
          <h2>{title}</h2>
          <p>{detail}</p>
          <RetryButton onRetry={onRetry} />
        </div>
      </div>
    </div>
  )
}

function WarehouseScene() {
  return (
    <svg className="scene" viewBox="0 0 680 400" role="img" aria-label="Курьер ищет коробку на складе">
      <defs>
        <linearGradient id="startup-sky" x2="0" y2="1"><stop stopColor="#dce8ff"/><stop offset="1" stopColor="#f2f7ff"/></linearGradient>
        <linearGradient id="startup-shell" x2="1" y2=".1"><stop stopColor="#c5d6fa"/><stop offset=".2" stopColor="#f9fcff"/><stop offset=".42" stopColor="#fff"/><stop offset=".73" stopColor="#edf3ff"/><stop offset="1" stopColor="#9eb9ef"/></linearGradient>
        <linearGradient id="startup-blue" x2=".3" y2="1"><stop stopColor="#7f9dff"/><stop offset=".45" stopColor="#416fff"/><stop offset="1" stopColor="#2342c9"/></linearGradient>
        <linearGradient id="startup-amber" x2=".25" y2="1"><stop stopColor="#ffdc90"/><stop offset="1" stopColor="#ff9f3c"/></linearGradient>
        <linearGradient id="startup-red" x2=".25" y2="1"><stop stopColor="#ff9777"/><stop offset="1" stopColor="#fa4144"/></linearGradient>
        <linearGradient id="startup-night" x2=".3" y2="1"><stop stopColor="#425692"/><stop offset=".6" stopColor="#1b2f58"/><stop offset="1" stopColor="#112548"/></linearGradient>
        <g id="startup-parcel">
          <path d="M0 9 14 0H63L50 9Z" fill="#ffdd9e"/>
          <path d="M50 9 63 0V43L50 52Z" fill="#d97d36"/>
          <rect y="9" width="50" height="43" rx="2" fill="url(#startup-amber)"/>
          <path d="M19 9 33 0H45L31 9V21L25 18 19 21Z" fill="#fff1d2"/>
          <rect x="26" y="33" width="18" height="13" rx="2" fill="white"/>
          <path d="M30 36v7m3-7v7m4-7v7m3-7v7" stroke="#99603b" strokeWidth="2"/>
          <path d="M6 45h11" stroke="#ae6931" strokeWidth="2.4" strokeLinecap="round"/>
        </g>
        <g id="startup-tyre">
          <circle r="38" fill="#192d52"/>
          <circle r="34" fill="url(#startup-night)" stroke="#334777" strokeWidth="2"/>
          <circle r="23" fill="#172a51"/>
          <circle r="20" fill="url(#startup-shell)"/>
          <circle r="14" fill="#97b1e0"/>
          <circle r="9" fill="#edf5ff"/>
          <circle r="5" fill="#566e9c"/>
          <path d="M0-29H1M0 29H1M-29 0h1m57 0h1" stroke="#647699" strokeWidth="4" strokeLinecap="round"/>
        </g>
        <g id="startup-crate">
          <rect width="64" height="51" rx="4" fill="#d2e0fa"/>
          <path d="M24 0H40V17L32 14 24 17Z" fill="#eaf1ff"/>
          <rect x="7" y="38" width="21" height="6" rx="2" fill="#b5ccf2"/>
        </g>
        <g id="startup-rack">
          <rect x="0" y="98" width="10" height="266" rx="4" fill="#c2d5f5"/>
          <rect x="168" y="98" width="10" height="266" rx="4" fill="#c2d5f5"/>
          <path d="M6 191 172 349M172 191 6 349" stroke="#dce8fc" strokeWidth="6"/>
          <rect x="-5" y="175" width="188" height="14" rx="4" fill="#b5cdf4"/>
          <rect x="12" y="179" width="26" height="6" rx="2" fill="white"/>
          <circle cx="5" cy="182" r="2" fill="#849dce"/><circle cx="173" cy="182" r="2" fill="#849dce"/>
        </g>
      </defs>
      {/* Стеллажи и коробка, которая выдаёт себя в конце поездки */}
      <path d="M75 366Q43 318 91 265C147 203 89 139 209 77Q352 3 478 87C550 135 513 194 596 254Q654 293 605 366Z" fill="url(#startup-sky)"/>
      <g fill="#e0eafe">
        <path d="M152 318V83L266 30 380 83V318Z" opacity=".55"/>
        <path d="M342 327V134L461 78 572 134V327Z" opacity=".65"/>
      </g>
      <g opacity=".74">
        <use href="#startup-rack" x="65"/>
        <use href="#startup-crate" x="88" y="124"/>
        <use href="#startup-crate" x="158" y="124"/>
        <use href="#startup-crate" x="90" y="312"/>
        <use href="#startup-crate" x="90" y="257"/>
        <use href="#startup-crate" x="160" y="312"/>
        <use href="#startup-crate" x="160" y="257"/>
      </g>
      <g transform="translate(537 173)">
        <g className="clue"><use href="#startup-parcel" transform="translate(-45 -74) scale(1.43)"/></g>
      </g>
      <g className="rays" stroke="#ffac28" strokeWidth="6" strokeLinecap="round">
        <path d="m501 58-10-12m43 4V31m32 27 10-13"/>
      </g>
      <use href="#startup-rack" x="435"/>
      <rect x="451" y="170" width="143" height="6" rx="2" fill="#c8daf9"/>
      <path d="M37 365H643" stroke="#c0d3f4" strokeWidth="3" strokeLinecap="round"/>
      <ellipse cx="355" cy="370" rx="285" ry="10" fill="#dfebff"/>
      <rect x="428" y="359" width="117" height="8" rx="4" fill="#b3c9f1"/>
      {/* Пустая ячейка */}
      <g className="pallet">
        <g className="empty">
          <rect x="443" y="247" width="88" height="81" rx="8" fill="#fff5ef" fillOpacity=".92" stroke="#ff725d" strokeWidth="4" strokeDasharray="9 9" strokeLinecap="round"/>
          <path d="M476 249V267L487 263 498 267V249" fill="#ffd7c7"/>
          <path className="cross" d="m476 278 22 22m0-22-22 22" fill="none" stroke="#fc604e" strokeWidth="8" strokeLinecap="round"/>
        </g>
        <rect x="426" y="337" width="15" height="24" rx="3" fill="#b7753c"/>
        <rect x="531" y="337" width="15" height="24" rx="3" fill="#b7753c"/>
        <rect x="478" y="337" width="15" height="24" rx="3" fill="#b7753c"/>
        <rect x="421" y="331" width="130" height="14" rx="3" fill="#ffbf64"/>
        <rect x="421" y="355" width="130" height="8" rx="3" fill="#e7a14d"/>
      </g>
      {/* Погрузчик */}
      <g className="truck">
        <ellipse cx="274" cy="366" rx="144" ry="8" fill="#afc7f1"/>
        <g className="motion" fill="none" stroke="#84a4f6" strokeWidth="5" strokeLinecap="round">
          <path d="M119 262H143M125 277H137M120 292H137"/>
        </g>
        <rect x="375" y="143" width="23" height="193" rx="6" fill="#253964"/>
        <rect x="379" y="150" width="6" height="171" rx="3" fill="#627daf"/>
        <rect x="365" y="161" width="7" height="160" rx="3" fill="#95afd9"/>
        <path d="M347 303H385V327H347Z" fill="#142442"/>
        <g className="lift">
          <rect x="392" y="234" width="17" height="117" rx="5" fill="#455e8f"/>
          <path d="M398 345H494L519 350Q521 353 516 353H401Q393 353 393 345Z" fill="#25395f"/>
          <rect x="386" y="245" width="28" height="46" rx="5" fill="url(#startup-night)"/>
          <circle cx="400" cy="256" r="4" fill="#92addd"/>
          <circle cx="400" cy="279" r="4" fill="#92addd"/>
        </g>
        <g className="cab">
          <path d="M197 272 207 104H331L355 265" fill="none" stroke="#243964" strokeWidth="16" strokeLinejoin="round"/>
          <path d="M196 247 204 117M334 117 354 244" fill="none" stroke="#5873a1" strokeWidth="4" strokeLinecap="round"/>
          <path d="M200 259 191 213Q189 197 207 197H216Q227 197 230 213L237 251H281V269Z" fill="#354d7a"/>
          <rect x="206" y="67" width="29" height="30" rx="12" fill="url(#startup-amber)" stroke="#eb9235" strokeWidth="2"/>
          <path d="M213 84V79Q213 75 218 74" stroke="#fff9cd" strokeWidth="4" strokeLinecap="round" fill="none"/>
          <path className="beacon" d="M193 75 184 70M203 59 197 50M221 54V42M240 59 246 49M249 75 259 70" fill="none" stroke="#ffb132" strokeWidth="5" strokeLinecap="round"/>
          <rect x="201" y="89" width="39" height="10" rx="5" fill="#263859"/>
          <rect x="184" y="95" width="166" height="18" rx="9" fill="url(#startup-blue)"/>
          <path d="M195 99H338" stroke="#8eb4ff" strokeWidth="3" strokeLinecap="round"/>
          {/* Курьер */}
          <path d="M225 263V235Q225 207 251 205H268Q289 206 290 240L295 263Z" fill="url(#startup-blue)"/>
          <path d="M228 222V262H241V209Q232 211 228 222ZM272 207 279 261H290L284 216Z" fill="#ffb331"/>
          <rect x="247" y="188" width="27" height="28" rx="12" fill="#e79562"/>
          <g className="head">
            <path d="M224 149Q212 172 230 193L239 199H261L260 144Z" fill="#452f42"/>
            <rect x="233" y="135" width="78" height="69" rx="29" fill="#ffbe87"/>
            <path d="M234 159Q237 190 259 200L276 204H253Q230 200 227 178Z" fill="#ed9562"/>
            <path d="M228 143Q221 160 235 178L247 176 252 156 269 150 248 139Z" fill="#4a3041"/>
            <circle cx="238" cy="177" r="11" fill="#ffb783"/>
            <path d="M234 177Q237 172 241 178" stroke="#dc7d50" strokeWidth="3" strokeLinecap="round" fill="none"/>
            <g className="face">
              <g className="eyes" fill="#312942">
                <rect x="270" y="168" width="7" height="12" rx="3.5"/>
                <rect x="298" y="168" width="7" height="12" rx="3.5"/>
              </g>
              <path d="M267 162 275 159M299 159 306 162" fill="none" stroke="#604050" strokeWidth="3" strokeLinecap="round"/>
              <ellipse cx="267" cy="185" rx="7" ry="3.5" fill="#f28a64"/>
              <ellipse className="mouth" cx="289" cy="191" rx="4" ry="4" fill="#753b37"/>
            </g>
            <path d="M219 154Q222 119 262 119Q295 118 308 148L257 157 223 160Z" fill="url(#startup-blue)"/>
            <path d="M232 144Q242 125 262 125" stroke="#88acff" strokeWidth="4" strokeLinecap="round" fill="none"/>
            <path d="M258 150Q306 137 318 146Q326 154 307 155H257Z" fill="#243fbe"/>
            <path d="M258 150Q299 139 318 146" stroke="#729bff" strokeWidth="4" fill="none" strokeLinecap="round"/>
          </g>
          <path d="M302 268 324 228M306 219 339 236" fill="none" stroke="#20335b" strokeWidth="10" strokeLinecap="round"/>
          <path d="M261 226 277 242 310 233" stroke="#ffb783" strokeWidth="18" strokeLinejoin="round" strokeLinecap="round" fill="none"/>
          <path d="M256 221 269 236" stroke="#3657db" strokeWidth="26" strokeLinecap="round"/>
          <circle cx="311" cy="231" r="12" fill="#ffbf8b"/>
          <path d="M330 253V240Q330 234 339 234H360V264H322Z" fill="#253b68"/>
          {/* Кузов и знак РАКЕТЫ */}
          <path d="M151 273Q151 250 174 250H241L262 265H361L375 300V334H170Q151 334 151 315Z" fill="url(#startup-blue)" stroke="#274ac6" strokeWidth="2"/>
          <path d="M156 267Q159 255 175 255H238L258 270H352" fill="none" stroke="#8baaff" strokeWidth="4" strokeLinecap="round"/>
          <path d="M151 301H226L249 327H296L321 298H371V340H169Z" fill="#21335c"/>
          <rect x="146" y="271" width="13" height="22" rx="5" fill="#ff7059"/>
          <path d="M175 270H204M175 279H201" fill="none" stroke="#1b3caa" strokeWidth="5" strokeLinecap="round"/>
          <rect x="346" y="273" width="24" height="13" rx="5" fill="#ffdd70" stroke="#263b93" strokeWidth="3"/>
          <g transform="translate(251 272) scale(1.17) rotate(45 16 16)">
            <RocketGlyph />
          </g>
        </g>
        <g transform="translate(201 327)"><g className="wheel"><use href="#startup-tyre"/></g></g>
        <g transform="translate(337 327)"><g className="wheel"><use href="#startup-tyre"/></g></g>
      </g>
      <g className="question">
        <path d="M371 125 378 100A37 37 0 1 1 397 114Z" fill="url(#startup-red)" stroke="#fff" strokeWidth="4" strokeLinejoin="round"/>
        <path d="M400 69C400 55 425 55 425 69 425 79 412 78 412 87" stroke="#fff" strokeWidth="8" strokeLinecap="round" fill="none"/>
        <circle cx="412" cy="99" r="4.3" fill="white"/>
      </g>
    </svg>
  )
}
