export function Illustration() {
  return (
    <svg
      className="illustration"
      viewBox="0 0 480 330"
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="plate" x1="0" y1="0" x2="0.86" y2="1">
          <stop stopColor="#588fff" />
          <stop offset="1" stopColor="#2349cc" />
        </linearGradient>
        <linearGradient id="ice" x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#fff" />
          <stop offset="1" stopColor="#a2c5ff" />
        </linearGradient>
        <path
          id="layer"
          d="M110 93q-14-8 0-16l116-61q14-7 28 0l116 61q14 8 0 16l-116 61q-14 7-28 0Z"
        />
        <pattern id="grid" width="16" height="16" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1.2" fill="#4872d4" opacity=".21" />
        </pattern>
      </defs>
      <ellipse cx="240" cy="181" rx="226" ry="123" fill="url(#grid)" />
      <g stroke="#7da5f1" strokeWidth="1.5" strokeDasharray="5 5">
        <path d="m239 7-218 115q-10 7 0 14l217 116q3 2 7 0l214-115q10-8 0-14L240 7Z" />
        <path d="M20 127v74l215 113q5 2 10 0l215-113v-74M240 250v65" />
      </g>
      <g stroke="#4776da" strokeWidth="1.4">
        <use href="#layer" y="130" fill="#3167e1" opacity=".2" stroke="none" />
        <use href="#layer" y="116" fill="#618fe9" />
        <use href="#layer" y="107" fill="url(#ice)" />
        <use href="#layer" y="72" fill="#4777dc" />
        <use href="#layer" y="63" fill="url(#ice)" />
        <use href="#layer" y="28" fill="#173bb5" />
        <use href="#layer" y="19" fill="url(#plate)" />
      </g>
      <path
        d="m177 105 63-33 63 33-63 33Z"
        stroke="#d9e8ff"
        strokeWidth="2"
        opacity=".64"
      />
      <path d="m198 105 42-22 42 22-42 22Z" fill="white" />
      <path d="m221 105 19-10 19 10-19 10Z" fill="#3864e6" />
      <g fill="#4573e6" stroke="white" strokeWidth="3">
        <circle cx="20" cy="128" r="6" />
        <circle cx="460" cy="128" r="6" />
        <circle cx="240" cy="315" r="6" />
        <circle cx="240" cy="8" r="6" />
      </g>
    </svg>
  )
}
