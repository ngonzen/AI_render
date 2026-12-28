# encoding: UTF-8
# Render AI: registers the SketchUp extension. The work is in render_ai_export/main.rb.
require 'sketchup.rb'
require 'extensions.rb'

module RenderAiExport
  unless defined?(EXTENSION)
    EXTENSION = SketchupExtension.new('Render AI Export', File.join('render_ai_export', 'main'))
    EXTENSION.description = 'Xuất ảnh nét và camera của các scene sang app Render AI.'
    EXTENSION.version = '1.0.0'
    Sketchup.register_extension(EXTENSION, true)
  end
end
