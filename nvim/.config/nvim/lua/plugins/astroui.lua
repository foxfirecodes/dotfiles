---@type LazySpec
return {
  {
    "folke/tokyonight.nvim",
    opts = { style = "night" },
  },
  { "dasupradyumna/midnight.nvim", lazy = false, priority = 1000 },

  {
    "AstroNvim/astroui",
    ---@type AstroUIOpts
    opts = {
      colorscheme = "midnight",
    },
  },
}
