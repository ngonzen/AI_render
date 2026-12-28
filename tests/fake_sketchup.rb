# encoding: UTF-8
# Just enough of the SketchUp Ruby API to run the exporter outside SketchUp (tests/test_sketchup.py).
main, png, inbox = ARGV.map { |a| a.dup.force_encoding('UTF-8') }

def file_loaded?(_) = false
def file_loaded(_) = nil

module UI
  def self.menu(_) = Struct.new(:x) { def add_item(_) = nil }.new
end

module Sketchup
  Color = Struct.new(:r, :g, :b)
  Camera = Struct.new(:eye, :target, :up) do
    attr_accessor :perspective, :fov, :height, :aspect_ratio
    def perspective? = perspective
  end
end

def camera(fov)
  c = Sketchup::Camera.new([0, 0, 0], [1, 0, 0], [0, 0, 1])
  c.perspective = true
  c.fov = fov
  c.aspect_ratio = 0.0
  c
end

Layer = Struct.new(:visible) do
  def visible? = visible
end
Page = Struct.new(:name, :camera)
View = Struct.new(:camera, :png) do
  def vpwidth = 1600
  def vpheight = 900
  def write_image(opts)
    File.binwrite(opts[:filename], File.binread(png))
    true
  end
end
Pages = Struct.new(:list, :view, :selected_page) do
  def to_a = list
  def selected_page=(page)
    self[:selected_page] = page
    view.camera = page.camera
  end
end
Model = Struct.new(:title, :active_view, :pages, :rendering_options, :shadow_info, :options, :layers)

view = View.new(camera(50.0), png)
pages = Pages.new([Page.new('Mặt tiền', camera(35.0)), Page.new('Góc trái', camera(40.0))], view, nil)
model = Model.new('Quán bánh mì', view, pages, { 'RenderMode' => 3, 'Texture' => true },
                  { 'DisplayShadows' => true }, { 'PageOptions' => { 'ShowTransition' => true } }, [Layer.new(true)])

require main
RenderAiExport.export(model, inbox)
ok = model.rendering_options['RenderMode'] == 3 && model.rendering_options['Texture'] == true &&
     model.shadow_info['DisplayShadows'] == true && model.options['PageOptions']['ShowTransition'] == true &&
     view.camera.fov == 50.0
puts 'restored' if ok
