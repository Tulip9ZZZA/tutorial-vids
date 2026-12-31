# SOP-DEMO-001 :: Deploy your first widget
@meta aspect=16:9 fps=24 output=both language=en voice=en-US-AriaNeural presenter=atlas

## S01 :: Intro :: Meet the widget console
@pose greeting
@source ui_mockup
@script Welcome to the **Widget Console**... In the next ninety seconds you will ship your first widget, following this standard operating procedure step by step.
@caption 0.0-4.2 | Welcome to the **Widget Console**.
@caption 4.2-8.4 | You will ship your **first widget** in ninety seconds.
@callout 3.0-8.0 | bbox=auto | Deploy widget

## S02 :: Setup :: Open the deploy console
@pose open_reveal
@capture url=fixtures/widget_console.html wait=1.0 spot=#nav-deploy:Deploy_nav spot=#env-chip:Production_chip mask=.pii-email
@script Open the deploy console from the operations menu... The environment chip must read Production before you continue.
@caption 0.0-4.6 | Open the **deploy console** from the operations menu.
@caption 4.6-8.8 | The environment chip must read **Production**.

## S03 :: Deploy :: Fill the deploy form
@pose count_3
@capture url=fixtures/widget_console.html wait=0.8 actions=[{"click":"#nav-deploy"},{"wait":0.6}] spot=#deploy-button:Run_button spot=#widget-name:Widget_name_field
@script Fill the deploy form with the widget name and target region... Then press the Run deploy button once.
@caption 0.0-4.4 | Fill the **widget name** and **target region**.
@caption 4.4-8.6 | Then press the **Run deploy** button once.

## S04 :: Verify :: Watch the pipeline finish
@pose framing
@source ui_mockup
@duration 7.8
@script The pipeline streams build, test, and ship stages... Do not close the tab while the progress bar is moving.
@caption 0.0-4.0 | The pipeline streams **build, test, ship** stages.
@caption 4.0-7.4 | Do not close the tab while the **progress bar** moves.
@callout 4.2-7.6 | bbox=auto | Pipeline progress
@callout 1.0-3.8 | bbox=auto | Build stage

## S05 :: Wrap :: Your widget is live
@pose open_reveal
@source ui_mockup
@duration 7.2
@script Your widget is live and the audit log has your name on it... ขั้นตอนง่าย ๆ เพียงเท่านี้ ใครในทีมก็ทำตามได้ทันทีครับ
@caption 0.0-4.2 | Your widget is **live** and the **audit log** is stamped.
@caption 4.2-7.0 | เท่านี้ก็เสร็จ — ใครในทีมก็**ทำตามได้ทันที**
