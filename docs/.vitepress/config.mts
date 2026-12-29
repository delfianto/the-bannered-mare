import { defineConfig } from 'vitepress'
import { apiSidebar } from './sidebar.api.ts'
import { architectureSidebar } from './sidebar.architecture.ts'
import { guideSidebar } from './sidebar.guide.ts'
import { providersSidebar } from './sidebar.providers.ts'
import { sillytavernSidebar } from './sidebar.sillytavern.ts'

export default defineConfig({
  title: 'The Bannered Mare',
  description:
    'User guide, deployment docs, and technical reference for The Bannered Mare — a self-hosted, AI-powered roleplay platform.',
  base: '/the-bannered-mare/',
  srcExclude: ['superpowers/**'],
  markdown: {
    // Escape Vue interpolation syntax ({{ }}) inside inline code spans so that
    // ST macro literals like `{{pipe}}` are not processed as Vue template
    // expressions by the compiler.
    config(md) {
      const defaultCodeInline = md.renderer.rules.code_inline!
      md.renderer.rules.code_inline = function (...args) {
        const html = defaultCodeInline(...args)
        return html.replace(/\{\{/g, '&#123;&#123;').replace(/\}\}/g, '&#125;&#125;')
      }
    },
  },
  themeConfig: {
    search: { provider: 'local' },
    nav: [
      { text: 'User Guide', link: '/guide/' },
      { text: 'Deploy (Docker)', link: '/guide/docker' },
      { text: 'LLM Providers', link: '/providers/' },
      {
        text: 'Developer Docs',
        items: [
          { text: 'Architecture', link: '/architecture/' },
          { text: 'API Reference', link: '/api/' },
          { text: 'SillyTavern Study', link: '/sillytavern/' },
        ],
      },
    ],
    sidebar: {
      '/guide/': guideSidebar,
      '/architecture/': architectureSidebar,
      '/api/': apiSidebar,
      '/providers/': providersSidebar,
      '/sillytavern/': sillytavernSidebar,
    },
    socialLinks: [
      { icon: 'github', link: 'https://github.com/delfianto/the-bannered-mare' },
    ],
  },
})
