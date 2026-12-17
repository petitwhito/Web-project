<?php
  function check_login($con)
  {
     if(isset($_SESSION['user_id']))
     {
      //Display page without login
      $id = $_SESSION['user_id'];
      $stmt = mysqli_prepare($con, "select * from users where user_id = ? limit 1");
      $result = false;
      if($stmt)
      {
        mysqli_stmt_bind_param($stmt, "s", $id);
        mysqli_stmt_execute($stmt);
        $result = mysqli_stmt_get_result($stmt);
      }
      if($result && mysqli_num_rows($result) > 0)
      {
        $user_data = mysqli_fetch_assoc($result);
        return $user_data;
      }
     }

  }

function rand_num($length)
{

	$text = "";
	if($length < 5)
	{
		$length = 5;
	}

	$len = rand(4,$length);

	for ($i=0; $i < $len; $i++) { 
		# code...

		$text .= rand(0,9);
	}

	return $text;
}
?>