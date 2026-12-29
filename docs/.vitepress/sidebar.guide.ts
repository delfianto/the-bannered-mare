import type { DefaultTheme } from 'vitepress'

export const guideSidebar: DefaultTheme.SidebarItem[] = [
  {
    text: 'User Guide',
    items: [
      { text: 'Overview', link: '/guide/' },
      { text: 'Deploy with Docker', link: '/guide/docker' },
      { text: 'Run Standalone', link: '/guide/standalone' },
      { text: 'Connect Providers & Models', link: '/guide/connecting-providers' },
      { text: 'Using the App', link: '/guide/using-the-app' },
      { text: 'Configuration & Troubleshooting', link: '/guide/configuration' },
    ],
  },
]
